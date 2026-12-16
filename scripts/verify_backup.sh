#!/usr/bin/env bash
# Diễn tập khôi phục: nạp bản dump mới nhất (hoặc FILE) vào một database tạm, đếm dòng các bảng chính, rồi xóa DB tạm.
#   scripts/verify_backup.sh [FILE]
# Thoát mã khác 0 nếu pg_restore lỗi hoặc bảng bắt buộc không tồn tại.
source "$(dirname "$0")/_pg.sh"

file="${1:-$(latest_dump)}"
if [[ -z "$file" || ! -f "$file" ]]; then
  log "không tìm thấy file dump (BACKUP_DIR=$BACKUP_DIR)"
  exit 1
fi
scratch="verify_$(date '+%Y%m%d%H%M%S')_$$"
cleanup() { pg_run dropdb --if-exists "$scratch" >/dev/null 2>&1 || true; }
trap cleanup EXIT

log "khôi phục $file vào database tạm $scratch"
pg_run createdb "$scratch"
pg_run pg_restore --no-owner --no-privileges --exit-on-error -d "$scratch" <"$file"

status=0
printf '%-20s %10s\n' "bảng" "số dòng"
for t in schema_migrations users orgs subscriptions conversations messages usage_events \
         legal_documents legal_chunks legal_articles legal_edges; do
  if [[ "$(psql_q "$scratch" "SELECT to_regclass('public.$t') IS NOT NULL")" != "t" ]]; then
    printf '%-20s %10s\n' "$t" "THIẾU"
    case "$t" in schema_migrations) ;; *) status=1 ;; esac
    continue
  fi
  # Đọc toàn bộ dòng (bỏ qua RLS) giống job hệ thống.
  n="$(psql_q "$scratch" "SELECT set_config('app.bypass_rls','on',false); SELECT count(*) FROM $t" | tail -n 1)"
  printf '%-20s %10s\n' "$t" "$n"
done
if [[ $status -eq 0 ]]; then log "OK: bản sao lưu khôi phục được"; else log "LỖI: thiếu bảng bắt buộc"; fi
exit $status
