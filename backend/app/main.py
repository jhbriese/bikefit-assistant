"""FastAPI-Anwendung: REST-API unter /api, Web-Oberfläche (Ordner ``frontend``) unter /."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from . import auth, config, db, worker
from .api.auth_routes import router as auth_router
from .api.routes import router as data_router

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
app.include_router(auth_router)
# alle fachlichen Endpunkte nur mit Anmeldung
app.include_router(data_router, dependencies=[Depends(auth.require_user)])


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


class NoCacheStatic(StaticFiles):
    """Oberflächen-Dateien nicht cachen – Änderungen am Design sind sofort sichtbar."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


# eigene Dateien (z. B. Logo) aus dem Konfigurationsordner: <config>/assets/logo.png -> /custom/logo.png
app.mount("/custom", NoCacheStatic(directory=config.ASSETS_DIR, check_dir=False), name="custom")
app.mount("/", NoCacheStatic(directory=config.FRONTEND_DIR, html=True), name="frontend")
