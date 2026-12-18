"""BikeFit Assistant starten.

    python run.py            # HTTP  auf Port 8000 (Einstellung in config/settings.json)
    python run.py --https    # HTTPS mit selbstsigniertem Zertifikat (certs/)
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn  # noqa: E402

from app import config  # noqa: E402


def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main() -> None:
    srv = config.settings().get("server", {})
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("BIKEFIT_HOST", srv.get("host", "0.0.0.0")))
    ap.add_argument("--port", type=int, default=int(os.environ.get("BIKEFIT_PORT", srv.get("port", 8000))))
    ap.add_argument("--https", action="store_true", help="HTTPS mit Zertifikat aus certs/ (siehe scripts/make_cert.py)")
    ap.add_argument("--reload", action="store_true", help="Entwicklungsmodus: Neustart bei Codeänderungen")
    args = ap.parse_args()

    ssl = {}
    scheme = "http"
    if args.https:
        cert, key = ROOT / "certs" / "cert.pem", ROOT / "certs" / "key.pem"
        if not cert.exists():
            sys.exit("Kein Zertifikat gefunden – zuerst 'python scripts/make_cert.py' ausführen.")
        ssl = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
        scheme = "https"

    if Path("/.dockerenv").exists() or os.environ.get("BIKEFIT_IN_CONTAINER"):
        # Im Container ist die eigene IP die interne Docker-Adresse – für das iPad nutzlos.
        host = os.environ.get("HOST_HOSTNAME") or "<IP-des-Servers>"
        print(f"\n  BikeFit Assistant läuft im Container (interner Port {args.port}).\n"
              f"    Aufruf im LAN:  {scheme}://{host}:<veröffentlichter Port>  bzw. über den Reverse-Proxy\n")
    else:
        print(f"\n  BikeFit Assistant läuft:\n    am PC:      {scheme}://localhost:{args.port}\n"
              f"    am iPad:    {scheme}://{local_ip()}:{args.port}\n")
    # Hinter einem Reverse-Proxy (z. B. Nginx Proxy Manager): Adressen der Proxys, deren
    # X-Forwarded-*-Header vertraut wird. "*" = allen (nur wenn der Port nicht direkt erreichbar ist).
    proxies = os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload,
                app_dir=str(ROOT / "backend"), proxy_headers=True, forwarded_allow_ips=proxies,
                timeout_graceful_shutdown=3,  # offene Display-Verbindungen blockieren das Beenden nicht
                **ssl)


if __name__ == "__main__":
    main()
