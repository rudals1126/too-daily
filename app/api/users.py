import logging
from fastapi import APIRouter, Depends, HTTPException, status, Request, Form
from sqlalchemy.orm import Session
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from datetime import timedelta, datetime
from sqlalchemy import func
import secrets

from app.database.database import get_db
from app.database import models
from app.core.utils import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token
)

# 엑셀 기록 기능
from app.scripts.loge_excel import (
    register_user,
    save_login_history,
    delete_user_safe
)

logging.basicConfig(level=logging.INFO)
router = APIRouter(prefix="/users", tags=["users"])


# ---------------------------
# 사용자 정보 스키마
# ---------------------------
class UserProfileUpdate(BaseModel):
    bio: str


# ---------------------------
# 현재 로그인 사용자 가져오기
# ---------------------------
def get_current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("access_token")
    if not token:
        return None

    user_id = decode_access_token(token)
    if not user_id:
        return None

    return db.query(models.User).filter(models.User.id == user_id).first()


# ==========================================================
# 1. 로그인 API
# ==========================================================
@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.username == username).first()

    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않습니다.")

    # JWT 생성
    token = create_access_token({"user_id": user.id}, timedelta(minutes=60))

    # 엑셀 로그인 기록
    save_login_history(user.id)

    response = RedirectResponse("/posts", status_code=303)
    response.set_cookie("access_token", token, httponly=True, max_age=3600)

    return response


# ==========================================================
# 2. 회원가입 API (엑셀 기록 포함)
# ==========================================================
@router.post("/register")
def register(
    username: str = Form(...),
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db)
):
    if password != confirm_password:
        raise HTTPException(400, "비밀번호가 일치하지 않습니다")

    # DB 중복 체크
    exists = db.query(models.User).filter(
        (models.User.email == email) | (models.User.username == username)
    ).first()

    if exists:
        raise HTTPException(400, "이미 존재하는 사용자입니다.")

    # DB 저장
    new_user = models.User(
        username=username,
        email=email,
        hashed_password=hash_password(password)
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # 엑셀에도 저장
    register_user(username, email, password)

    return RedirectResponse("/user/login", status_code=303)


# ==========================================================
# 3. 로그아웃 API
# ==========================================================
@router.get("/logout")
def logout():
    response = RedirectResponse("/user/login", status_code=303)
    response.delete_cookie("access_token")
    return response


# ==========================================================
# 4. 프로필 조회 API
# ==========================================================
@router.get("/profile-data")
def get_profile(current_user=Depends(get_current_user)):
    if not current_user:
        raise HTTPException(401, "로그인이 필요합니다.")

    return {
        "username": current_user.username,
        "email": current_user.email,
        "bio": getattr(current_user, "bio", "")
    }


# ==========================================================
# 5. 프로필 수정 API
# ==========================================================
@router.put("/profile-data")
def update_profile(
    data: UserProfileUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not current_user:
        raise HTTPException(401, "로그인이 필요합니다.")

    setattr(current_user, "bio", data.bio)
    db.commit()

    return {"message": "프로필이 성공적으로 수정되었습니다."}


# ==========================================================
# 6. 비밀번호 재설정 (임시비밀번호 발급)
# ==========================================================
@router.post("/reset-password")
def reset_password(
    username: str = Form(...),
    email: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(
        models.User.username == username,
        models.User.email == email
    ).first()

    if not user:
        raise HTTPException(404, "해당 사용자를 찾을 수 없습니다.")

    temp_pw = secrets.token_urlsafe(8)
    user.hashed_password = hash_password(temp_pw)
    db.commit()

    return {"message": "임시 비밀번호 발급 완료", "temp_password": temp_pw}


# ==========================================================
# 7. 비밀번호 변경 API
# ==========================================================
@router.post("/change-password")
def change_pw(
    username: str = Form(...),
    old_password: str = Form(...),
    new_password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.username == username).first()

    if not user:
        raise HTTPException(404, "사용자 없음")

    if not verify_password(old_password, user.hashed_password):
        raise HTTPException(401, "기존 비밀번호가 올바르지 않습니다.")

    user.hashed_password = hash_password(new_password)
    db.commit()

    return {"message": "비밀번호 변경 완료"}


# ==========================================================
# 8. 계정 삭제 API (엑셀 기록 포함)
# ==========================================================
@router.delete("/delete-account")
def delete_account(
    username: str,
    email: str,
    password: str
):
    # 엑셀에서 삭제 + 로그인 기록 + 댓글 기록 삭제
    delete_user_safe(username, email, password)

    return {"message": f"{username} 계정 삭제 완료"}
