#!/usr/bin/env bash
# Diễn tập khôi phục: nạp bản sao lưu vào một database tạm, kiểm tra bảng và số dòng, rồi xóa DB tạm.
#   scripts/verify_backup.sh [FILE]           # FILE: .dump, .dump.gpg hoặc .dump.age; mặc định bản mới nhất trong backups/
#   VERIFY_FROM_REMOTE=1 scripts/verify_backup.sh   # tải bản mới nhất từ BACKUP_REMOTE, giải mã rồi khôi phục
# Kiểm tra số dòng tối thiểu: VERIFY_MIN_ROWS="bảng=số ..." (mặc định "legal_documents=1 legal_chunks=1 plans=1").
# Thành công -> ghi $BACKUP_DIR/.last_verify_ok (epoch) cho scripts/alert_check.py.
# Thoát mã khác 0 nếu tải / giải mã / pg_restore lỗi, thiếu bảng bắt buộc hoặc số dòng dưới mức tối thiểu.
# shellcheck source=scripts/_pg.sh
source "$(dirname "$0")/_pg.sh"

: "${VERIFY_MIN_ROWS:=legal_documents=1 legal_chunks=1 plans=1}"
workdir="$(mktemp -d)"
scratch="verify_$(date '+%Y%m%d%H%M%S')_$$"
# shellcheck disable=SC2329 # gọi qua trap
cleanup() {
  pg_run dropdb --if-exists "$scratch" >/dev/null 2>&1 || true
  rm -rf -- "$workdir"
}
trap cleanup EXIT

file="${1:-}"
if [[ -z "$file" && "${VERIFY_FROM_REMOTE:-0}" == "1" ]]; then
  [[ -n "${BACKUP_REMOTE:-}" ]] || { log "VERIFY_FROM_REMOTE=1 cần BACKUP_REMOTE"; exit 1; }
  name="$(remote_list | tail -n 1)"
  [[ -n "$name" ]] || { log "không có bản sao lưu nào trên $BACKUP_REMOTE"; exit 1; }
  log "tải $name từ $BACKUP_REMOTE"
  remote_get "$name" "$workdir/$name"
  file="$workdir/$name"
fi
file="${file:-$(latest_dump)}"
if [[ -z "$file" || ! -f "$file" ]]; then
  log "không tìm thấy file dump (BACKUP_DIR=$BACKUP_DIR)"
  exit 1
fi
case "$file" in
  *.gpg | *.age)
    plain="$workdir/restore.dump"
    log "giải mã $file"
    decrypt_file "$file" "$plain"
    ;;
  *) plain="$file" ;;
esac

log "khôi phục $file vào database tạm $scratch"
pg_run createdb "$scratch"
pg_run pg_restore --no-owner --no-privileges --exit-on-error -d "$scratch" <"$plain"

min_rows() { # min_rows <bảng> -> số dòng tối thiểu (0 nếu không đặt)
  local kv
  for kv in $VERIFY_MIN_ROWS; do
    if [[ "${kv%%=*}" == "$1" ]]; then echo "${kv#*=}"; return; fi
  done
  echo 0
}

status=0
printf '%-20s %10s\n' "bảng" "số dòng"
for t in schema_migrations plans users orgs subscriptions payment_orders conversations messages usage_events \
         legal_documents legal_chunks legal_articles legal_edge_reviews; do
  if [[ "$(psql_q "$scratch" "SELECT to_regclass('public.$t') IS NOT NULL")" != "t" ]]; then
    printf '%-20s %10s\n' "$t" "THIẾU"
    case "$t" in schema_migrations) ;; *) status=1 ;; esac
    continue
  fi
  # Đọc toàn bộ dòng (bỏ qua RLS) giống job hệ thống.
  n="$(psql_q "$scratch" "SELECT set_config('app.bypass_rls','on',false); SELECT count(*) FROM $t" | tail -n 1)"
  want="$(min_rows "$t")"
  if [[ "$n" -lt "$want" ]]; then
    printf '%-20s %10s  < %s\n' "$t" "$n" "$want"
    status=1
  else
    printf '%-20s %10s\n' "$t" "$n"
  fi
done
if [[ $status -eq 0 ]]; then
  log "OK: bản sao lưu khôi phục được"
  mkdir -p "$BACKUP_DIR" && date '+%s' >"$BACKUP_DIR/.last_verify_ok"
else
  log "LỖI: thiếu bảng bắt buộc hoặc số dòng dưới mức tối thiểu"
fi
exit $status
