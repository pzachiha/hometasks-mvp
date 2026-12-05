# app/scheduler.py
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
# from apscheduler.triggers.cron import CronTrigger  # <-- Раскомментируй для продакшена
import requests
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.config import settings
from app.models import Task, User

# Создаем ОТДЕЛЬНЫЙ синхронный движок для шедулера
# APScheduler работает в отдельном потоке и не поддерживает asyncpg
SYNC_DB_URL = settings.DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://")
sync_engine = create_engine(SYNC_DB_URL)

def send_telegram_message(chat_id: int, text: str):
    """Отправляет сообщение через Bot API"""
    url = f"https://api.telegram.org/bot{settings.BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id, 
        "text": text, 
        "parse_mode": "HTML"
    }
    try:
        response = requests.post(url, json=payload, timeout=5)
        if response.status_code != 200:
            print(f"Ошибка отправки Telegram: {response.text}")
    except Exception as e:
        print(f"Ошибка сети при отправке уведомления: {e}")

def check_and_notify():
    """Проверяет просроченные задачи и отправляет напоминания"""
    print("🔔 Проверка уведомлений...")
    
    with Session(sync_engine) as session:
        # 🔥 ТЕСТОВЫЙ РЕЖИМ: Берем ВСЕ невыполненные задачи с исполнителем
        # В продакшене здесь должна быть проверка даты (last_reminder_at + frequency_days < now)
        stmt = select(Task).where(
            Task.is_active == True, 
            Task.completed_at == None,
            Task.assigned_to_telegram_id != None
        )
        tasks = session.execute(stmt).scalars().all()
        
        if not tasks:
            print("Нет задач для уведомления")
            return
            
        print(f"Найдено {len(tasks)} задач для уведомления")
        
        for task in tasks:
            # Находим пользователя по telegram_id
            user_stmt = select(User).where(User.telegram_id == task.assigned_to_telegram_id)
            user = session.execute(user_stmt).scalar_one_or_none()
            
            if user and user.telegram_id:
                msg = (
                    f"🔔 <b>Напоминание о задаче!</b>\n\n"
                    f"Задача: <i>{task.title}</i>\n"
                    f"Группа ID: {task.group_id}\n"
                    f"Пожалуйста, отметьте выполнение в приложении."
                )
                send_telegram_message(int(user.telegram_id), msg)
                print(f"✅ Уведомление отправлено пользователю {user.telegram_id}")
            else:
                print(f"⚠️ Пользователь с ID {task.assigned_to_telegram_id} не найден")

# Инициализация шедулера
scheduler = BackgroundScheduler()

def start_scheduler():
    # 🔥 ТЕСТОВЫЙ ВАРИАНТ: Каждую минуту
    scheduler.add_job(
        check_and_notify, 
        IntervalTrigger(minutes=1), 
        id="test_reminder", 
        replace_existing=True
    )
    
    # ✅ ПРОДАКШЕН ВАРИАНТ (раскомментируй после теста):
    # scheduler.add_job(
    #     check_and_notify, 
    #     CronTrigger(hour=10, minute=0), 
    #     id="daily_reminder", 
    #     replace_existing=True
    # )
    
    scheduler.start()
    print("✅ APScheduler запущен (ТЕСТОВЫЙ РЕЖИМ: раз в минуту)")

def stop_scheduler():
    scheduler.shutdown()
    print("🛑 APScheduler остановлен")