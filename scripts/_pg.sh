# shellcheck shell=bash
# Hàm dùng chung cho backup.sh / restore.sh / verify_backup.sh.
#
# Chọn cách chạy lệnh Postgres (theo thứ tự):
#   1. PG_CONTAINER=<tên container>   -> docker exec -i <container> ... (ví dụ legal-infra-pg)
#   2. service "postgres" của docker compose đang chạy -> docker compose exec -T postgres ...
#   3. binary pg_dump/pg_restore/psql trên máy, kết nối bằng biến libpq: PGHOST, PGPORT, PGUSER, PGPASSWORD
# Tên database: PGDATABASE (mặc định "legal"); user: PGUSER (mặc định "legal").

set -euo pipefail

: "${PGDATABASE:=legal}"
: "${PGUSER:=legal}"
: "${BACKUP_DIR:=backups}"
: "${BACKUP_KEEP:=7}"

pg_mode() {
  if [[ -n "${PG_CONTAINER:-}" ]]; then
    echo container
  elif docker compose ps --status running -q postgres 2>/dev/null | grep -q .; then
    echo compose
  else
    echo local
  fi
}

# pg_run <lệnh> [tham số...] — chạy pg_dump/pg_restore/psql/createdb/dropdb ở đúng chỗ; stdin được chuyển tiếp.
pg_run() {
  case "$(pg_mode)" in
    container) docker exec -i -e PGUSER="$PGUSER" "$PG_CONTAINER" "$@" ;;
    compose) docker compose exec -T -e PGUSER="$PGUSER" postgres "$@" ;;
    local) "$@" ;;
  esac
}

psql_q() { # psql_q <db> <sql> — in kết quả không định dạng
  pg_run psql -X -v ON_ERROR_STOP=1 -At -d "$1" -c "$2"
}

latest_dump() {
  ls -1t "$BACKUP_DIR"/*.dump 2>/dev/null | head -n 1
}

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >&2; }
