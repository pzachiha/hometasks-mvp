from fastapi import APIRouter, Depends, HTTPException, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import User
from app.auth import verify_telegram_init_data, create_access_token
import json

router = APIRouter(prefix="/auth", tags=["Auth"])

@router.post("/login")
async def login(
    init_data: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Принимает initData от Telegram WebApp, проверяет подпись 
    и возвращает JWT токен + данные пользователя.
    """
    # 1. Проверяем подпись initData
    try:
        parsed_data = verify_telegram_init_data(init_data)
    except HTTPException as e:
        raise e
    
    # 2. Извлекаем данные пользователя из initData
    user_json = parsed_data.get("user")
    if not user_json:
        raise HTTPException(status_code=400, detail="User data missing in initData")
        
    user_data = json.loads(user_json)
    
    # 🔥 ИСПРАВЛЕНИЕ: Явно приводим ID к int сразу после парсинга JSON
    telegram_id = int(user_data.get("id"))
    username = user_data.get("username")
    first_name = user_data.get("first_name")
    
    if not telegram_id:
        raise HTTPException(status_code=400, detail="Telegram ID missing")

    # 3. Ищем или создаем пользователя в БД
    stmt = select(User).where(User.telegram_id == telegram_id)
    result = await db.execute(stmt)
    db_user = result.scalar_one_or_none()
    
    if not db_user:
        # Если пользователя нет — создаем (без группы пока)
        db_user = User(
            telegram_id=telegram_id,
            username=username or first_name or f"user_{telegram_id}"
        )
        db.add(db_user)
        await db.commit()
        await db.refresh(db_user)

    # 4. Генерируем JWT токен (sub должен быть строкой для JWT)
    token = create_access_token(data={"sub": str(telegram_id)})
    
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "telegram_id": telegram_id,
            "username": db_user.username
        }
    }