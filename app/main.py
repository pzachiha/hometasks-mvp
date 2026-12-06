from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.base import Base
from app.database import engine
from app.scheduler import start_scheduler, stop_scheduler

from app.api import groups, tasks, stats, auth

# Регистрируем модели в metadata.
from app import models


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Создаёт только отсутствующие таблицы.
    # Изменения существующих таблиц выполняются через Alembic.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    start_scheduler()

    yield

    stop_scheduler()
    await engine.dispose()


app = FastAPI(
    title="HomeTasks Split MVP",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth.router, prefix="/api/v1")
app.include_router(groups.router, prefix="/api/v1")
app.include_router(tasks.router, prefix="/api/v1")
app.include_router(stats.router, prefix="/api/v1")


@app.get("/app", response_class=HTMLResponse)
async def serve_frontend(request: Request):
    with open("templates/test_frontend.html", "r", encoding="utf-8") as file:
        return HTMLResponse(content=file.read())


@app.get("/health")
def health_check():
    return {"status": "ok"}
