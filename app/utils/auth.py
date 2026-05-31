from datetime import datetime, timedelta, timezone
from typing import Optional
from jose import jwt, JWTError
from passlib.context import CryptContext

# ---------------------------------------------
# 1. 비밀번호 해싱 설정
# ---------------------------------------------
# Bcrypt 해싱 방식 사용
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """평문 비밀번호와 해시된 비밀번호를 비교합니다."""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """비밀번호를 해시하여 반환합니다."""
    return pwd_context.hash(password)


# ---------------------------------------------
# 2. JWT 토큰 설정 및 함수
# ---------------------------------------------
# 💡 실제 프로젝트에서는 이 값들을 환경 변수에서 가져와야 합니다.
SECRET_KEY = "your-very-secret-key"  # 안전한 비밀 키로 대체하세요
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7일

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    JWT Access Token을 생성합니다.
    - data: 토큰에 담을 정보 (예: {"sub": user_id})
    - expires_delta: 만료 시간
    """
    to_encode = data.copy()
    
    # 만료 시간 설정
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire, "sub": str(data["user_id"])})
    
    # 토큰 인코딩
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def decode_access_token(token: str) -> Optional[dict]:
    """
    JWT Access Token을 디코딩하고 검증합니다.
    - 성공 시 토큰 데이터 (payload) 반환
    - 실패 시 None 반환
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None