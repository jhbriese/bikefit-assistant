#!/bin/sh
# Starts the server as user PUID:PGID (Unraid default: 99:100 = nobody:users)
# so that files in the mounted folders get the right permissions.
set -e
umask "${UMASK:-002}"
PUID="${PUID:-99}"
PGID="${PGID:-100}"

mkdir -p "$BIKEFIT_DATA_DIR" "$BIKEFIT_CONFIG_DIR"

if [ "$(id -u)" = "0" ]; then
  # only fix files with the wrong owner (fast even with many videos)
  find "$BIKEFIT_DATA_DIR" "$BIKEFIT_CONFIG_DIR" \( ! -user "$PUID" -o ! -group "$PGID" \) \
    -exec chown "$PUID:$PGID" {} + 2>/dev/null || true
  exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups python /app/run.py "$@"
fi
exec python /app/run.py "$@"
