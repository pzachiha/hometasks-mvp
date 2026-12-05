# app/scheduler.py
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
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
    """Отправляет сообщение через Telegram Bot API"""
    url = f"https://api.telegram.org/bot{settings.BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML"
    }
    try:
        response = requests.post(url, json=payload, timeout=5)
        if response.status_code != 200:
            print(f"[Scheduler] Ошибка отправки Telegram: {response.text}")
    except Exception as e:
        print(f"[Scheduler] Ошибка сети при отправке уведомления: {e}")


def check_and_notify():
    """Проверяет невыполненные задачи и отправляет напоминания"""
    print("[Scheduler] 🔔 Запуск проверки уведомлений...")

    with Session(sync_engine) as session:
        # Ищем ТОЛЬКО активные, невыполненные задачи с назначенным исполнителем
        stmt = select(Task).where(
            Task.is_active == True,
            Task.completed_at.is_(None),  # Явная проверка на NULL
            Task.assigned_to_telegram_id.isnot(None)
        )
        tasks = session.execute(stmt).scalars().all()

        if not tasks:
            print("[Scheduler] Нет задач для уведомления")
            return

        print(f"[Scheduler] Найдено {len(tasks)} задач для уведомления")

        for task in tasks:
            # Находим пользователя по telegram_id
            user_stmt = select(User).where(
                User.telegram_id == task.assigned_to_telegram_id
            )
            user = session.execute(user_stmt).scalar_one_or_none()

            if user and user.telegram_id:
                msg = (
                    f"🔔 <b>Напоминание о задаче!</b>\n\n"
                    f"Задача: <i>{task.title}</i>\n"
                    f"Группа ID: {task.group_id}\n"
                    f"Пожалуйста, отметьте выполнение в приложении."
                )
                send_telegram_message(int(user.telegram_id), msg)
                print(f"[Scheduler] ✅ Уведомление отправлено пользователю {user.telegram_id}")
            else:
                print(f"[Scheduler] ⚠️ Пользователь с ID {task.assigned_to_telegram_id} не найден")


# Инициализация шедулера
scheduler = BackgroundScheduler()


def start_scheduler():
    """Запускает планировщик с ежедневной проверкой в 10:00"""
    scheduler.add_job(
        check_and_notify,
        CronTrigger(hour=10, minute=0, timezone="Asia/Krasnoyarsk"),
        id="daily_reminder",
        replace_existing=True
    )

    scheduler.start()
    print("[Scheduler] ✅ APScheduler запущен (ежедневно в 10:00 МСК)")


def stop_scheduler():
    """Останавливает планировщик при завершении работы приложения"""
    scheduler.shutdown()
    print("[Scheduler] 🛑 APScheduler остановлен")