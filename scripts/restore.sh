#!/usr/bin/env bash
# Khôi phục một bản dump. An toàn theo hai bước:
#   1. nạp vào database tạm "<db>_restore" và kiểm tra (đếm dòng)
#   2. hoán đổi: ngắt kết nối, đổi tên <db> -> <db>_old_<ts>, <db>_restore -> <db>
#      (DB cũ được giữ lại để quay lui; xóa tay khi đã chắc chắn)
#   scripts/restore.sh FILE              # hỏi xác nhận trước khi hoán đổi
#   CONFIRM=yes scripts/restore.sh FILE  # không hỏi (dùng trong script)
#   scripts/restore.sh FILE --dry-run    # chỉ bước 1 (giống verify_backup.sh nhưng giữ DB tạm)
# Nên dừng api trước khi hoán đổi (docker compose stop api), rồi khởi động lại.
# shellcheck source=scripts/_pg.sh
source "$(dirname "$0")/_pg.sh"

file="${1:-}"
mode="${2:-}"
if [[ -z "$file" || ! -f "$file" ]]; then
  echo "cách dùng: $0 FILE [--dry-run]" >&2
  exit 1
fi
target="$PGDATABASE"
scratch="${target}_restore"
old="${target}_old_$(date '+%Y%m%d%H%M%S')"

log "bước 1: nạp $file vào $scratch"
pg_run dropdb --if-exists "$scratch"
pg_run createdb "$scratch"
pg_run pg_restore --no-owner --no-privileges --exit-on-error -d "$scratch" <"$file"
for t in users legal_chunks; do
  n="$(psql_q "$scratch" "SELECT set_config('app.bypass_rls','on',false); SELECT count(*) FROM $t" | tail -n 1)"
  log "  $t: $n dòng"
done

if [[ "$mode" == "--dry-run" ]]; then
  log "dry-run: giữ $scratch, không hoán đổi"
  exit 0
fi
if [[ "${CONFIRM:-}" != "yes" ]]; then
  read -r -p "Hoán đổi $scratch -> $target (DB hiện tại đổi tên thành $old)? gõ 'yes': " ans
  [[ "$ans" == "yes" ]] || { log "hủy"; exit 1; }
fi

log "bước 2: hoán đổi"
psql_q postgres "SELECT pg_terminate_backend(pid) FROM pg_stat_activity
                 WHERE datname IN ('$target', '$scratch') AND pid <> pg_backend_pid()" >/dev/null
psql_q postgres "ALTER DATABASE \"$target\" RENAME TO \"$old\"" || true
psql_q postgres "ALTER DATABASE \"$scratch\" RENAME TO \"$target\""
log "xong. DB cũ: $old (xóa bằng: dropdb $old khi đã kiểm tra)"
