"""FastAPI entry point."""

from fastapi import FastAPI

from app.api import health

app = FastAPI(title="TravelSync AI", version="0.1.0")
app.include_router(health.router)
