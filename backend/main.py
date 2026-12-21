"""Top-level ASGI entrypoint exporting FastAPI `app` for Vercel Services."""

from app.main import app

__all__ = ["app"]
