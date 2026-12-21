"""FastAPI application: REST API under /api, web interface (folder ``frontend``) under /."""
from __future__ import annotations

import logging
import mimetypes
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import auth, config, db, i18n, migrations, worker
from .api.admin_routes import CSS_FILES
from .api.admin_routes import router as admin_router
from .api.i18n_routes import router as i18n_router
from .api import privacy_routes
from .privacy import erase
from .api.auth_routes import router as auth_router
from .api import display_routes
from .api.routes import router as data_router

mimetypes.add_type("application/manifest+json", ".webmanifest")  # web app manifest (installation)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _SkipHealthz(logging.Filter):
    """Keep health check requests (every 30 s) out of the access log."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "/healthz" not in record.getMessage()


logging.getLogger("uvicorn.access").addFilter(_SkipHealthz())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    migrations.run()
    erase.purge_trash()
    auth.bootstrap_admin()
    worker.start()
    yield


app = FastAPI(title="BikeFit Assistant", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(i18n.lang_middleware)
app.include_router(auth_router)
app.include_router(admin_router)   # administrators only
app.include_router(i18n_router)
app.include_router(privacy_routes.public_router)   # customers with their personal consent link
app.include_router(privacy_routes.router)
app.include_router(privacy_routes.admin_router)
app.include_router(display_routes.display_router)   # display PC (API key)
app.include_router(display_routes.control_router)
app.include_router(display_routes.admin_router)
# all domain endpoints require sign-in
app.include_router(data_router, dependencies=[Depends(auth.require_user)])


@app.get("/css/{name}", include_in_schema=False)
def stylesheet(name: str):
    """theme.css/report.css: own version from the settings page, otherwise the default."""
    if name in CSS_FILES and (config.CUSTOM_CSS_DIR / name).exists():
        path = config.CUSTOM_CSS_DIR / name
    else:
        path = config.FRONTEND_DIR / "css" / name
        if "/" in name or not path.is_file():
            raise i18n.error(404, "error.not_found")
    return FileResponse(path, media_type="text/css", headers={"Cache-Control": "no-cache"})


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


class NoCacheStatic(StaticFiles):
    """Do not cache interface files – design changes are visible immediately."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


class CustomAssets(NoCacheStatic):
    """Uploaded files: never execute scripts (e.g. in SVG logos)."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp


# own files (e.g. logo) from the config folder: <config>/assets/logo.png -> /custom/logo.png
app.mount("/custom", CustomAssets(directory=config.ASSETS_DIR, check_dir=False), name="custom")
app.mount("/", NoCacheStatic(directory=config.FRONTEND_DIR, html=True), name="frontend")
