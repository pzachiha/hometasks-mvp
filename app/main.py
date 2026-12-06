from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from app.base import Base
from app.database import engine
from app.scheduler import start_scheduler, stop_scheduler
from app.api import groups, tasks, stats, auth

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        from sqlalchemy import text
        try:
            # Переносим старых пользователей из users.group_id в group_members
            migration_sql = """
            INSERT INTO group_members (user_id, group_id)
            SELECT u.id, u.group_id 
            FROM users u 
            WHERE u.group_id IS NOT NULL 
            AND NOT EXISTS (
                SELECT 1 FROM group_members gm 
                WHERE gm.user_id = u.id AND gm.group_id = u.group_id
            )
            ON CONFLICT DO NOTHING;
            """
            await conn.execute(text(migration_sql))
            await conn.commit()
            print("Старые данные участников мигрированы в group_members")
        except Exception as e:
            print(f"Миграция данных не требуется или уже выполнена: {e}")

    start_scheduler()
    yield
    stop_scheduler()

app = FastAPI(title="HomeTasks Split MVP", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

# Разрешаем CORS для всех источников (важно для Telegram WebApp!)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Подключаем роутеры API
app.include_router(auth.router, prefix="/api/v1")
app.include_router(groups.router, prefix="/api/v1")
app.include_router(tasks.router, prefix="/api/v1")
app.include_router(stats.router, prefix="/api/v1")

# НОВЫЙ ЭНДПОИНТ ДЛЯ ФРОНТЕНДА
@app.get("/app", response_class=HTMLResponse)
async def serve_frontend(request: Request):
    with open("templates/test_frontend.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.get("/health")
def health_check():
    return {"status": "ok"}