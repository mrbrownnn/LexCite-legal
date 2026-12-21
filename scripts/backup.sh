#!/usr/bin/env bash
# Sao lưu Postgres bằng pg_dump định dạng custom (-Fc) vào backups/<db>-YYYYmmdd-HHMMSS.dump, giữ BACKUP_KEEP bản mới nhất,
# rồi (nếu đặt BACKUP_REMOTE) mã hóa và đẩy bản sao ra ngoài máy chủ, xóa bản off-site cũ hơn BACKUP_REMOTE_KEEP_DAYS.
#   scripts/backup.sh                 # dùng compose / PG_CONTAINER / pg_dump trên máy (xem scripts/_pg.sh)
#   BACKUP_KEEP=14 scripts/backup.sh
# Biến (đặt trong /srv/legalrag/.env hoặc EnvironmentFile của systemd; xem docs/operations.md mục 4):
#   BACKUP_REMOTE              s3://bucket/prefix (aws cli, AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY/AWS_ENDPOINT_URL)
#                              hoặc remote:path của rclone (R2, B2, S3, ...)
#   BACKUP_AGE_RECIPIENTS      khóa công khai age (phân cách bằng dấu phẩy) — khuyên dùng
#   BACKUP_PASSPHRASE          hoặc mật khẩu gpg đối xứng (AES256)
#   BACKUP_REMOTE_KEEP_DAYS    số ngày giữ bản off-site (mặc định 30; 0 = không xóa)
# Có BACKUP_REMOTE mà không có khóa mã hóa -> lỗi (không bao giờ đẩy bản dump rõ ra ngoài).
# Ghi trạng thái vào $BACKUP_DIR/.last_backup (epoch) để scripts/alert_check.py cảnh báo khi quá hạn.
# Sau khi sao lưu nên chạy scripts/verify_backup.sh (make backup đã gọi sẵn).
# shellcheck source=scripts/_pg.sh
source "$(dirname "$0")/_pg.sh"

: "${BACKUP_REMOTE_KEEP_DAYS:=30}"
if [[ -n "${BACKUP_REMOTE:-}" && -z "$(encrypt_ext)" ]]; then
  log "LỖI: BACKUP_REMOTE cần BACKUP_AGE_RECIPIENTS hoặc BACKUP_PASSPHRASE (không đẩy bản dump chưa mã hóa)"
  exit 1
fi

mkdir -p "$BACKUP_DIR"
ts="$(date '+%Y%m%d-%H%M%S')"
out="$BACKUP_DIR/${PGDATABASE}-${ts}.dump"
tmp="$out.partial"

log "pg_dump $PGDATABASE -> $out (chế độ $(pg_mode))"
pg_run pg_dump -Fc --no-owner --no-privileges -d "$PGDATABASE" >"$tmp"
if [[ ! -s "$tmp" ]]; then
  rm -f -- "$tmp"
  log "LỖI: file dump rỗng"
  exit 1
fi
mv -- "$tmp" "$out"
chmod 600 "$out"
log "xong: $(du -h "$out" | cut -f1)"

# Giữ BACKUP_KEEP bản mới nhất.
# shellcheck disable=SC2012 # tên file do script này đặt
ls -1t "$BACKUP_DIR"/"${PGDATABASE}"-*.dump 2>/dev/null | tail -n +$((BACKUP_KEEP + 1)) | while read -r old; do
  log "xóa bản cũ $old"
  rm -f -- "$old"
done

if [[ -n "${BACKUP_REMOTE:-}" ]]; then
  enc="$out.$(encrypt_ext)"
  trap 'rm -f -- "$enc"' EXIT
  log "mã hóa ($(encrypt_ext)) và đẩy lên $BACKUP_REMOTE ($(remote_tool))"
  encrypt_file "$out" "$enc"
  remote_put "$enc"
  if [[ "$BACKUP_REMOTE_KEEP_DAYS" -gt 0 ]]; then
    cutoff="$(days_ago "$BACKUP_REMOTE_KEEP_DAYS")"
    remote_list | while read -r name; do
      if [[ "$(backup_day "$name")" < "$cutoff" ]]; then
        log "xóa bản off-site cũ $name"
        remote_delete "$name"
      fi
    done
  fi
  log "off-site: xong"
fi

date '+%s' >"$BACKUP_DIR/.last_backup"
echo "$out"
