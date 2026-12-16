#!/usr/bin/env bash
# Sao lưu Postgres bằng pg_dump định dạng custom (-Fc) vào backups/<db>-YYYYmmdd-HHMMSS.dump, giữ BACKUP_KEEP bản mới nhất.
#   scripts/backup.sh                 # dùng compose / PG_CONTAINER / pg_dump trên máy (xem scripts/_pg.sh)
#   BACKUP_KEEP=14 scripts/backup.sh
# Sau khi sao lưu nên chạy scripts/verify_backup.sh (make backup đã gọi sẵn).
source "$(dirname "$0")/_pg.sh"

mkdir -p "$BACKUP_DIR"
ts="$(date '+%Y%m%d-%H%M%S')"
out="$BACKUP_DIR/${PGDATABASE}-${ts}.dump"
tmp="$out.partial"

log "pg_dump $PGDATABASE -> $out (chế độ $(pg_mode))"
pg_run pg_dump -Fc --no-owner --no-privileges -d "$PGDATABASE" >"$tmp"
if [[ ! -s "$tmp" ]]; then
  rm -f "$tmp"
  log "LỖI: file dump rỗng"
  exit 1
fi
mv "$tmp" "$out"
chmod 600 "$out"
log "xong: $(du -h "$out" | cut -f1)"

# Giữ BACKUP_KEEP bản mới nhất.
ls -1t "$BACKUP_DIR"/"${PGDATABASE}"-*.dump 2>/dev/null | tail -n +$((BACKUP_KEEP + 1)) | while read -r old; do
  log "xóa bản cũ $old"
  rm -f -- "$old"
done
echo "$out"
