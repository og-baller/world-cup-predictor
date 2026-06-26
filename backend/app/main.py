"""
FastAPI entrypoint.

Run from the backend/ folder with:
    uvicorn app.main:app --reload

Creates any missing tables on startup and enables CORS for the Vite dev server.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.db.session import init_db
from app.scheduler import shutdown_scheduler, start_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(title="World Cup 2026 Predictor API", version="0.1.0", lifespan=lifespan)

# Allow the React/Vite dev server to call the API during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
def root():
    return {"service": "World Cup 2026 Predictor API", "status": "ok", "docs": "/docs"}
