"""AEGIX Backend v0.1 - FastAPI application entry point."""
from fastapi import FastAPI

from app.errors import register_error_handlers
from app.routers import auth, cameras, violations

app = FastAPI(
    title="AEGIX Backend",
    version="0.1.0",
    description=(
        "First backend version: log in, manage cameras, submit a test violation, "
        "list it, and review it (confirmed / false_alarm). No AI model, no video, no frontend."
    ),
)
register_error_handlers(app)

app.include_router(auth.router)
app.include_router(cameras.router)
app.include_router(violations.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
