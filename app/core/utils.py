import bcrypt
import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional

from app.database.database import get_db
import app.database.models

# ======================================================
# JWT 설정
# ======================================================
SECRET_KEY = "YOUR_SECRET_KEY"      # 👉 반드시 나중에 환경변수로 교체 필요
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60


# OAuth2PasswordBearer (FastAPI 문서 호환용, 실제 사용 없음)
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="users/login")


# ======================================================
# 1. 비밀번호 해싱 / 검증
# ======================================================
def hash_password(password: str) -> str:
    """bcrypt를 사용해 비밀번호 해싱"""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    """평문 비밀번호와 해시 비교"""
    return bcrypt.checkpw(plain.encode(), hashed.encode())


# ======================================================
# 2. JWT 액세스 토큰 생성
# ======================================================
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """JWT Access Token 생성"""
    to_encode = data.copy()

    expire = datetime.utcnow() + (expires_delta or timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    ))
    to_encode.update({"exp": expire})

    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# ======================================================
# 3. JWT 디코딩 → user_id 반환
# ======================================================
def decode_access_token(token: str) -> Optional[int]:
    """토큰을 디코딩하고 user_id 추출"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload.get("user_id")
    except jwt.PyJWTError:
        return None


# ======================================================
# 4. 현재 로그인된 유저 반환 (쿠키 기반)
# ======================================================
def get_current_user(request: Request, db: Session = Depends(get_db)):
    """
    access_token 쿠키가 유효하면 User 객체 반환
    없거나 만료/변조되었으면 None 반환
    """
    token = request.cookies.get("access_token")
    if not token:
        return None

    user_id = decode_access_token(token)
    if user_id is None:
        return None

    user = db.query(app.database.models.User).filter(
        app.database.models.User.id == user_id
    ).first()

    return user
