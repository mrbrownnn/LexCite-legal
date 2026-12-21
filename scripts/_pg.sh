# shellcheck shell=bash
# Hàm dùng chung cho backup.sh / restore.sh / verify_backup.sh.
#
# Chọn cách chạy lệnh Postgres (theo thứ tự):
#   1. PG_CONTAINER=<tên container>   -> docker exec -i <container> ... (ví dụ legal-infra-pg)
#   2. service "postgres" của docker compose đang chạy -> docker compose exec -T postgres ...
#   3. binary pg_dump/pg_restore/psql trên máy, kết nối bằng biến libpq: PGHOST, PGPORT, PGUSER, PGPASSWORD
# PG_MODE=container|compose|local ép một cách cụ thể (bỏ qua dò tìm).
# Tên database: PGDATABASE (mặc định "legal"); user: PGUSER (mặc định "legal").

set -euo pipefail

: "${PGDATABASE:=legal}"
: "${PGUSER:=legal}"
: "${BACKUP_DIR:=backups}"
: "${BACKUP_KEEP:=7}"

pg_mode() {
  if [[ -n "${PG_MODE:-}" ]]; then
    echo "$PG_MODE"
  elif [[ -n "${PG_CONTAINER:-}" ]]; then
    echo container
  elif grep -q . <<<"$(docker compose ps --status running -q postgres 2>/dev/null)"; then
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
  # shellcheck disable=SC2012 # tên file do backup.sh đặt, không có ký tự lạ
  ls -1t "$BACKUP_DIR"/*.dump 2>/dev/null | head -n 1
}

# ---------------------------------------------------------------- mã hóa + lưu trữ ngoài máy chủ
# BACKUP_PASSPHRASE      -> gpg đối xứng AES256 (đuôi .gpg)
# BACKUP_AGE_RECIPIENTS  -> age, khóa công khai (đuôi .age); giải mã cần BACKUP_AGE_IDENTITY (file khóa bí mật)
#                           nên máy chủ chỉ giữ khóa công khai: kẻ chiếm máy chủ không đọc được bản sao off-site.
# BACKUP_REMOTE          -> s3://bucket/prefix (aws cli; S3-compatible: đặt AWS_ENDPOINT_URL)
#                           hoặc <remote rclone>:<đường dẫn> (rclone, cấu hình trong rclone.conf / RCLONE_CONFIG_*)
encrypt_ext() {
  if [[ -n "${BACKUP_AGE_RECIPIENTS:-}" ]]; then echo age
  elif [[ -n "${BACKUP_PASSPHRASE:-}" ]]; then echo gpg
  else echo ""
  fi
}

encrypt_file() { # encrypt_file <in> <out>
  case "$(encrypt_ext)" in
    age)
      local args=() r
      for r in ${BACKUP_AGE_RECIPIENTS//,/ }; do args+=(-r "$r"); done
      age "${args[@]}" -o "$2" "$1" ;;
    gpg)
      gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 3 --symmetric --cipher-algo AES256 \
        -o "$2" "$1" 3<<<"$BACKUP_PASSPHRASE" ;;
    *) log "LỖI: chưa cấu hình mã hóa (BACKUP_PASSPHRASE hoặc BACKUP_AGE_RECIPIENTS)"; return 1 ;;
  esac
}

decrypt_file() { # decrypt_file <in> <out> — theo đuôi file
  case "$1" in
    *.age)
      [[ -n "${BACKUP_AGE_IDENTITY:-}" ]] || { log "LỖI: cần BACKUP_AGE_IDENTITY để giải mã $1"; return 1; }
      age -d -i "$BACKUP_AGE_IDENTITY" -o "$2" "$1" ;;
    *.gpg)
      [[ -n "${BACKUP_PASSPHRASE:-}" ]] || { log "LỖI: cần BACKUP_PASSPHRASE để giải mã $1"; return 1; }
      gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt -o "$2" "$1" \
        3<<<"$BACKUP_PASSPHRASE" ;;
    *) cp -- "$1" "$2" ;;
  esac
}

remote_tool() { [[ "${BACKUP_REMOTE:-}" == s3://* ]] && echo aws || echo rclone; }

remote_put() { # remote_put <file> — tải lên BACKUP_REMOTE/<tên file>
  local dest
  dest="${BACKUP_REMOTE%/}/$(basename "$1")"
  if [[ "$(remote_tool)" == aws ]]; then aws s3 cp --only-show-errors "$1" "$dest"
  else rclone copyto "$1" "$dest"
  fi
}

remote_list() { # in tên các bản sao lưu trên BACKUP_REMOTE, cũ -> mới (tên chứa thời điểm nên sắp xếp được)
  if [[ "$(remote_tool)" == aws ]]; then aws s3 ls "${BACKUP_REMOTE%/}/" | awk '{print $NF}'
  else rclone lsf --files-only "${BACKUP_REMOTE%/}"
  fi | grep -E "^${PGDATABASE}-[0-9]{8}-[0-9]{6}\.dump(\.gpg|\.age)?$" | sort
}

remote_get() { # remote_get <tên> <file đích>
  if [[ "$(remote_tool)" == aws ]]; then aws s3 cp --only-show-errors "${BACKUP_REMOTE%/}/$1" "$2"
  else rclone copyto "${BACKUP_REMOTE%/}/$1" "$2"
  fi
}

remote_delete() { # remote_delete <tên>
  if [[ "$(remote_tool)" == aws ]]; then aws s3 rm --only-show-errors "${BACKUP_REMOTE%/}/$1"
  else rclone deletefile "${BACKUP_REMOTE%/}/$1"
  fi
}

# Tên file <db>-YYYYmmdd-HHMMSS.dump[.gpg|.age] -> YYYYmmdd (để so với ngày cắt giữ lại).
backup_day() { local n="${1#"${PGDATABASE}"-}"; echo "${n:0:8}"; }

days_ago() { # days_ago <N> -> YYYYmmdd (GNU date hoặc BSD date)
  date -u -d "-$1 days" '+%Y%m%d' 2>/dev/null || date -u -v "-$1d" '+%Y%m%d'
}

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >&2; }
