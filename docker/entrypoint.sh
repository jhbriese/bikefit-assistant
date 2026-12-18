#!/bin/sh
# Startet den Server als Benutzer PUID:PGID (Unraid-Standard: 99:100 = nobody:users),
# damit Dateien in den gemounteten Ordnern die richtigen Rechte haben.
set -e
umask "${UMASK:-002}"
PUID="${PUID:-99}"
PGID="${PGID:-100}"

mkdir -p "$BIKEFIT_DATA_DIR" "$BIKEFIT_CONFIG_DIR"

if [ "$(id -u)" = "0" ]; then
  # nur Dateien mit falschem Eigentümer anpassen (schnell auch bei vielen Videos)
  find "$BIKEFIT_DATA_DIR" "$BIKEFIT_CONFIG_DIR" \( ! -user "$PUID" -o ! -group "$PGID" \) \
    -exec chown "$PUID:$PGID" {} + 2>/dev/null || true
  exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups python /app/run.py "$@"
fi
exec python /app/run.py "$@"
