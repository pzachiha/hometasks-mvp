import hmac
import hashlib
from urllib.parse import parse_qsl
from fastapi import Depends, HTTPException, Header
from jose import jwt, JWTError
from datetime import datetime, timedelta
from app.config import settings

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 дней

def verify_telegram_init_data(init_data: str) -> dict:
    """Проверяет подпись initData от Telegram"""
    parsed = dict(parse_qsl(init_data))
    received_hash = parsed.pop("hash", None)
    
    if not received_hash:
        raise HTTPException(status_code=401, detail="No hash in initData")
    
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", settings.BOT_TOKEN.encode(), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
    
    if not hmac.compare_digest(calculated_hash, received_hash):
        raise HTTPException(status_code=401, detail="Invalid initData signature")
    
    return parsed

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(authorization: str = Header(...)):
    """Зависимость для защищённых эндпоинтов"""
    try:
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            raise ValueError
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
        
        # 🔥 ИСПРАВЛЕНИЕ: Явно приводим sub к int
        telegram_id_raw = payload.get("sub")
        telegram_id = int(telegram_id_raw)
        
        if telegram_id is None:
            raise ValueError
    except (ValueError, JWTError):
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    return {"telegram_id": telegram_id}