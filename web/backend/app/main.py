"""AI Influencer Studio — web version. Serves the API and the built React site.

Run from web/backend:  uvicorn app.main:app --port 8000
"""
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth_routes, billing, blog, instagram, studio
from . import db as database
from .config import missing_cloud_settings, settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# Stripe calls the webhook server-to-server, with its own signature
ORIGIN_CHECK_EXEMPT = {"/api/billing/webhook"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fermati subito invece di aspettare 30 s un MongoDB su localhost che non esiste
    required = missing_cloud_settings()
    if required:
        message = (
            f"Variabili mancanti su questo servizio: {', '.join(required)}. "
            "Impostale in Railway (servizio del sito → Variables) e applica le modifiche."
        )
        logger.error(message)
        raise RuntimeError(message)
    await database.create_indexes(database.db)
    await studio.release_interrupted_jobs(database.db)
    await blog.release_interrupted_generation()
    scheduler = studio.spawn(blog.daily_scheduler()) if settings.blog_scheduler_enabled else None
    if settings.blog_scheduler_enabled and not settings.blog_character_id:
        logger.warning("BLOG_SCHEDULER_ENABLED senza BLOG_CHARACTER_ID: imposta il personaggio in admin")
    missing = [
        name for name, value in (
            ("GEMINI_API_KEY", settings.gemini_api_key),
            ("FAL_KEY", settings.fal_key),
            ("STRIPE_SECRET_KEY", settings.stripe_secret_key or settings.billing_disabled),
        ) if not value
    ]
    if missing:
        logger.warning("Configurazione incompleta, mancano: %s", ", ".join(missing))
    yield
    if scheduler:
        scheduler.cancel()
    database.client.close()


app = FastAPI(title="AI Influencer Studio Web", lifespan=lifespan)


def _origin(value: str) -> str:
    parsed = urlparse(value)
    return f"{parsed.scheme}://{parsed.netloc}"


@app.middleware("http")
async def guard(request: Request, call_next):
    # Cookie sessions + SameSite=Lax already stop most cross-site requests;
    # also refuse state-changing calls coming from foreign web pages.
    if (
        request.method in UNSAFE_METHODS
        and request.url.path.startswith("/api/")
        and request.url.path not in ORIGIN_CHECK_EXEMPT
    ):
        origin = request.headers.get("origin")
        if origin and _origin(origin) not in {_origin(o) for o in settings.allowed_origins}:
            return JSONResponse({"detail": "Origine della richiesta non consentita"}, status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(settings.allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"],
)

app.include_router(auth_routes.router)
app.include_router(billing.router)
app.include_router(studio.router)
app.include_router(blog.router)
app.include_router(instagram.router)


@app.get("/api/health")
async def health():
    return {"ok": True}


# ---------------- Built frontend (single-page app) ----------------
dist = settings.frontend_dist
if (dist / "index.html").exists():
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
else:
    logger.warning("Frontend non compilato (%s): disponibile solo l'API", dist)
