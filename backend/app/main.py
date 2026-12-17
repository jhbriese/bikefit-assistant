"""FastAPI-Anwendung: REST-API unter /api, Web-Oberfläche (Ordner ``frontend``) unter /."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import config, db, worker
from .api.routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    worker.start()
    yield


app = FastAPI(title="BikeFit Assistant", lifespan=lifespan)
app.include_router(router)


class NoCacheStatic(StaticFiles):
    """Oberflächen-Dateien nicht cachen – Änderungen am Design sind sofort sichtbar."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


app.mount("/", NoCacheStatic(directory=config.FRONTEND_DIR, html=True), name="frontend")
