# app/scheduler.py
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import requests
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.database import Base # Импортируем Base, чтобы получить URL
from app.config import settings
from app.models import Task, User
from datetime import datetime

# Создаем ОТДЕЛЬНЫЙ синхронный движок для шедулера (APScheduler не любит async engine)
SYNC_DB_URL = settings.DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://")
sync_engine = create_engine(SYNC_DB_URL)

def send_telegram_message(chat_id: int, text: str):
    """Отправляет сообщение через Bot API"""
    url = f"https://api.telegram.org/bot{settings.BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Ошибка отправки уведомления: {e}")

def check_and_notify():
    """Проверяет просроченные задачи и отправляет напоминания"""
    with Session(sync_engine) as session:
        # Находим задачи, которые должны быть выполнены, но еще не выполнены
        # (Упрощенная логика: если last_completed_at + frequency_days < сейчас)
        # Для MVP просто берем все активные задачи без completed_at
        stmt = select(Task).where(
            Task.is_active == True, 
            Task.completed_at == None,
            Task.assigned_to_telegram_id != None
        )
        tasks = session.execute(stmt).scalars().all()
        
        for task in tasks:
            # Находим пользователя, чтобы узнать его chat_id (telegram_id)
            user_stmt = select(User).where(User.telegram_id == task.assigned_to_telegram_id)
            user = session.execute(user_stmt).scalar_one_or_none()
            
            if user:
                msg = (
                    f"🔔 <b>Напоминание о задаче!</b>\n\n"
                    f"Задача: <i>{task.title}</i>\n"
                    f"Группа ID: {task.group_id}\n"
                    f"Пожалуйста, отметьте выполнение."
                )
                send_telegram_message(user.telegram_id, msg)

# Инициализация шедулера
scheduler = BackgroundScheduler()
# Запускаем проверку каждый день в 10:00 утра
scheduler.add_job(check_and_notify, CronTrigger(hour=10, minute=0), id="daily_reminder", replace_existing=True)

def start_scheduler():
    scheduler.start()
    print("APScheduler запущен")

def stop_scheduler():
    scheduler.shutdown()