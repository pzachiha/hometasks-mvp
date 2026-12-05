from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.api import groups, tasks, stats, auth
from app.scheduler import start_scheduler, stop_scheduler

# 1. Сначала определяем lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    start_scheduler()
    yield
    stop_scheduler()

# 2. Создаем ОДИН экземпляр приложения с lifespan
app = FastAPI(title="HomeTasks Split MVP", lifespan=lifespan)

# 3. Настраиваем middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 4. Подключаем роутеры
app.include_router(auth.router, prefix="/api/v1")
app.include_router(groups.router, prefix="/api/v1")
app.include_router(tasks.router, prefix="/api/v1")
app.include_router(stats.router, prefix="/api/v1")

@app.get("/health")
def health_check():
    return {"status": "ok", "db": "postgresql"}