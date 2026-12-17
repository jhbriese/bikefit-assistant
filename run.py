"""BikeFit Assistant starten.

    python run.py            # HTTP  auf Port 8000 (Einstellung in config/settings.json)
    python run.py --https    # HTTPS mit selbstsigniertem Zertifikat (certs/)
"""
from __future__ import annotations

import argparse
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
    ap.add_argument("--host", default=srv.get("host", "0.0.0.0"))
    ap.add_argument("--port", type=int, default=srv.get("port", 8000))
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

    print(f"\n  BikeFit Assistant läuft:\n    am PC:      {scheme}://localhost:{args.port}\n"
          f"    am iPad:    {scheme}://{local_ip()}:{args.port}\n")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload,
                app_dir=str(ROOT / "backend"), **ssl)


if __name__ == "__main__":
    main()
