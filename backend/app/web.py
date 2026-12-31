"""Production entry point: one server for the API under /api and the built React app.

In development, Vite does this job (see frontend/vite.config.js).
"""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from app.main import app as api
from app.main import lifespan

DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


# The browser refuses scripts, frames and connections from anywhere else. The Google addresses are
# the ones that its login button needs.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' https://accounts.google.com/gsi/client",
        "style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style",
        "connect-src 'self' https://accounts.google.com/gsi/",
        "frame-src https://accounts.google.com/gsi/",
        "img-src 'self' data:",
        "font-src 'self' data:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Content-Type-Options": "nosniff",
}


class ReactApp(StaticFiles):
    """Serves files. Any other path, such as /trips/7, gets index.html and React Router decides."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            # A missing script must stay a 404. A page would only cause confusing errors.
            if exc.status_code != 404 or path.startswith("assets"):
                raise
            response = await super().get_response("index.html", scope)
        # File names in assets/ change with every build. index.html keeps its name.
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if path.startswith("assets") else "no-cache"
        )
        response.headers.update(SECURITY_HEADERS)
        return response


def create_site(static_dir: Path) -> FastAPI:
    # Startup code of a mounted app does not run, so the outer app needs the same lifespan.
    site = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    site.mount("/api", api)
    site.mount("/", ReactApp(directory=static_dir, html=True))
    return site


def create_default_site() -> FastAPI:
    return create_site(Path(os.environ.get("STATIC_DIR", DEFAULT_STATIC_DIR)))
