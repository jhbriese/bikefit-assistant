"""Start BikeFit Assistant.

    python run.py            # HTTP  on port 8000 (setting in config/settings.json)
    python run.py --https    # HTTPS with a self-signed certificate (certs/)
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
    ap.add_argument("--https", action="store_true", help="HTTPS with the certificate from certs/ (see scripts/make_cert.py)")
    ap.add_argument("--reload", action="store_true", help="development mode: restart on code changes")
    args = ap.parse_args()

    ssl = {}
    scheme = "http"
    if args.https:
        cert, key = ROOT / "certs" / "cert.pem", ROOT / "certs" / "key.pem"
        if not cert.exists():
            sys.exit("No certificate found – run 'python scripts/make_cert.py' first.")
        ssl = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
        scheme = "https"

    if Path("/.dockerenv").exists() or os.environ.get("BIKEFIT_IN_CONTAINER"):
        # Inside a container, our own IP is the internal Docker address – useless for the iPad.
        host = os.environ.get("HOST_HOSTNAME") or "<server-ip>"
        print(f"\n  BikeFit Assistant is running in a container (internal port {args.port}).\n"
              f"    Open in the LAN:  {scheme}://{host}:<published port>  or via the reverse proxy\n")
    else:
        print(f"\n  BikeFit Assistant is running:\n    on the PC:    {scheme}://localhost:{args.port}\n"
              f"    on the iPad:  {scheme}://{local_ip()}:{args.port}\n")
    # Behind a reverse proxy (e.g. Nginx Proxy Manager): addresses of the proxies whose
    # X-Forwarded-* headers are trusted. "*" = all (only if the port is not directly reachable).
    proxies = os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload,
                app_dir=str(ROOT / "backend"), proxy_headers=True, forwarded_allow_ips=proxies,
                timeout_graceful_shutdown=3,  # open display connections must not block shutdown
                **ssl)


if __name__ == "__main__":
    main()
