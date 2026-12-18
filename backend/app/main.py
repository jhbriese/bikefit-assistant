"""FastAPI-Anwendung: REST-API unter /api, Web-Oberfläche (Ordner ``frontend``) unter /."""
from __future__ import annotations

import logging
import mimetypes
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import auth, config, db, i18n, worker
from .api.admin_routes import CSS_FILES
from .api.admin_routes import router as admin_router
from .api.auth_routes import router as auth_router
from .api import display_routes
from .api.routes import router as data_router

mimetypes.add_type("application/manifest+json", ".webmanifest")  # Web-App-Manifest (Installation)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _SkipHealthz(logging.Filter):
    """Healthcheck-Aufrufe (alle 30 s) nicht ins Zugriffsprotokoll schreiben."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "/healthz" not in record.getMessage()


logging.getLogger("uvicorn.access").addFilter(_SkipHealthz())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    auth.bootstrap_admin()
    worker.start()
    yield


app = FastAPI(title="BikeFit Assistant", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(i18n.lang_middleware)
app.add_exception_handler(HTTPException, i18n.translated_http_exception_handler)
app.include_router(auth_router)
app.include_router(admin_router)   # nur Administratoren
app.include_router(display_routes.display_router)   # Display-PC (API-Key)
app.include_router(display_routes.control_router)
app.include_router(display_routes.admin_router)
# alle fachlichen Endpunkte nur mit Anmeldung
app.include_router(data_router, dependencies=[Depends(auth.require_user)])


@app.get("/css/{name}", include_in_schema=False)
def stylesheet(name: str):
    """theme.css/report.css: eigene Version aus der Einstellungsseite, sonst Standard."""
    if name in CSS_FILES and (config.CUSTOM_CSS_DIR / name).exists():
        path = config.CUSTOM_CSS_DIR / name
    else:
        path = config.FRONTEND_DIR / "css" / name
        if "/" in name or not path.is_file():
            raise HTTPException(404, "Nicht gefunden")
    return FileResponse(path, media_type="text/css", headers={"Cache-Control": "no-cache"})


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


class NoCacheStatic(StaticFiles):
    """Oberflächen-Dateien nicht cachen – Änderungen am Design sind sofort sichtbar."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


class CustomAssets(NoCacheStatic):
    """Hochgeladene Dateien: kein Skript ausführen (z. B. in SVG-Logos)."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp


# eigene Dateien (z. B. Logo) aus dem Konfigurationsordner: <config>/assets/logo.png -> /custom/logo.png
app.mount("/custom", CustomAssets(directory=config.ASSETS_DIR, check_dir=False), name="custom")
app.mount("/", NoCacheStatic(directory=config.FRONTEND_DIR, html=True), name="frontend")
