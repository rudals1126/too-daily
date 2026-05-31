from fastapi import FastAPI, Depends, Request, Form, HTTPException, UploadFile, File, status, Query
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi import Query
from app.database.database import SessionLocal

from app.database.models import Message
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List, Optional
from pathlib import Path
from sqlalchemy import or_
from typing import Optional
import os
import secrets
import logging
import asyncio
from datetime import datetime, date, timedelta



active_rooms = {}
active_rooms_lock = asyncio.Lock()
router = APIRouter()

# ============================================================
# 앱 초기화
# ============================================================
app = FastAPI()

# ============================================================
# Static / Templates
# ============================================================
BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory="static"), name="static")

# ============================================================
# DB / Models
# ============================================================
from app.database.database import Base, engine, get_db
from app.database.models import User, PostModel, Comment, PostLike, PostMedia, Follow , Notification
from app.scripts.loge_excel import init_excel, save_login_history

Base.metadata.create_all(bind=engine)
init_excel()

# ============================================================
# User utils
# ============================================================
from app.api.users import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user
)

# ============================================================
# Router
# ============================================================
logging.basicConfig(level=logging.INFO)

# ============================================================
# 로그인 / 회원가입 / 로그아웃
# ============================================================
@app.get("/user/login")
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/user/login")
def login_action(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "아이디 또는 비밀번호가 잘못되었습니다."
        }, status_code=401)

    save_login_history(user.id)

    token = create_access_token(
        data={"user_id": user.id},
        expires_delta=timedelta(minutes=60)
    )

    response = RedirectResponse("/", status_code=303)
    response.set_cookie("access_token", token, httponly=True, max_age=3600)
    return response

@app.get("/logout")
def logout():
    response = RedirectResponse("/user/login", status_code=303)
    response.delete_cookie("access_token")
    return response

@app.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse("signup.html", {"request": request})

@app.post("/register")
def register_action(
    request: Request,
    username: str = Form(...),
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db)
):
    if password != confirm_password:
        return templates.TemplateResponse("signup.html", {
            "request": request,
            "error": "비밀번호가 일치하지 않습니다."
        })

    exists = db.query(User).filter(
        (User.username == username) | (User.email == email)
    ).first()

    if exists:
        return templates.TemplateResponse("signup.html", {
            "request": request,
            "error": "이미 존재하는 아이디 또는 이메일입니다."
        })

    new_user = User(
        username=username,
        name=name,
        email=email,
        hashed_password=hash_password(password)
    )

    db.add(new_user)
    db.commit()

    return RedirectResponse("/user/login", status_code=303)


# ============================
# 아이디 찾기 (GET + POST)
# ============================
@app.get("/find-id")
def find_id_page(request: Request):
    return templates.TemplateResponse("find_id.html", {"request": request})


@app.post("/find-id")
def find_id_action(
    request: Request,
    email: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.email == email).first()

    if not user:
        return templates.TemplateResponse("find_id.html", {
            "request": request,
            "error": "해당 이메일로 등록된 계정을 찾을 수 없습니다."
        })

    return templates.TemplateResponse("find_id.html", {
        "request": request,
        "result": f"회원님의 아이디는 '{user.username}' 입니다."
    })


# ============================
# 비밀번호 찾기 (GET + POST)
# ============================
@app.get("/find-password")
def find_password_page(request: Request):
    return templates.TemplateResponse("find_password.html", {"request": request})


@app.post("/find-password")
def find_password_action(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(
        User.username == username,
        User.email == email
    ).first()

    if not user:
        return templates.TemplateResponse("find_password.html", {
            "request": request,
            "error": "일치하는 회원 정보를 찾을 수 없습니다."
        })

    temp_pw = secrets.token_hex(4)  # 8자리 임시 비밀번호
    user.hashed_password = hash_password(temp_pw)
    db.commit()

    return templates.TemplateResponse("find_password.html", {
        "request": request,
        "success": "임시 비밀번호가 발급되었습니다.",
        "temp_password": temp_pw
    })



# ============================
# 비밀번호 변경 (GET + POST)
# ============================
@app.get("/change-password")
def change_password_page(
    request: Request,
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    return templates.TemplateResponse("change_password.html", {
        "request": request,
        "current_user": current_user
    })


@app.post("/change-password")
def change_password_action(
    request: Request,
    old_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    if not verify_password(old_password, current_user.hashed_password):
        return templates.TemplateResponse("change_password.html", {
            "request": request,
            "error": "현재 비밀번호가 일치하지 않습니다."
        })

    if new_password != confirm_password:
        return templates.TemplateResponse("change_password.html", {
            "request": request,
            "error": "새 비밀번호가 서로 다릅니다."
        })

    current_user.hashed_password = hash_password(new_password)
    db.commit()

    return templates.TemplateResponse("change_password.html", {
        "request": request,
        "success": "비밀번호가 성공적으로 변경되었습니다!"
    })


# ============================
# 회원탈퇴 (GET + POST)
# ============================
@app.get("/delete-account")
def delete_account_page(
    request: Request,
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    return templates.TemplateResponse("delete_account.html", {
        "request": request,
        "current_user": current_user
    })

@app.post("/delete-account")
def delete_account_action(
    request: Request,   # 🔥 반드시 추가!
    password: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):

    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    # 비밀번호 확인
    if not verify_password(password, current_user.hashed_password):
        return templates.TemplateResponse("delete_account.html", {
            "request": request,
            "current_user": current_user,
            "error": "비밀번호가 일치하지 않습니다."
        })

    # 계정 삭제
    db.delete(current_user)
    db.commit()

    # 쿠키 삭제 후 로그인 페이지로
    response = RedirectResponse("/user/login", status_code=303)
    response.delete_cookie("access_token")
    return response


# ============================================================
# 홈
# ============================================================
@app.get("/")
def home(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    # 🔥 기본값 초기화
    posts_count = 0
    comments_count = 0
    unread_message_users = 0
    unread_message_count = 0
    total_likes_received = 0
    total_comments_received = 0
    total_followers = 0
    last_message = None
    recent_notifications = []
    today = date.today()

    if current_user:

        posts_count = db.query(PostModel).filter(
            PostModel.owner_id == current_user.id
        ).count()

        # 댓글 수
        comments_count = db.query(Comment).filter(
            Comment.user_id == current_user.id
        ).count()

        # ===============================
        # 📌 1) 메시지
        # ===============================

        # 안 읽은 메시지 총 개수
        unread_message_count = db.query(Message).filter(
            Message.receiver_id == current_user.id,
            Message.is_read == 0
        ).count()

        # 안 읽은 메시지가 있는 "사람 수"
        unread_message_users = (
            db.query(Message.sender_id)
            .filter(Message.receiver_id == current_user.id, Message.is_read == 0)
            .distinct()
            .count()
        )

        # 최근 받은 메시지 1개
        last_message = (
            db.query(Message)
            .filter(Message.receiver_id == current_user.id)
            .order_by(Message.id.desc())
            .first()
        )

        # ===============================
        # 📌 2) 좋아요 (내 게시글에 받은 총 좋아요 수)
        # ===============================
        total_likes_received = (
            db.query(PostLike)
            .join(PostModel, PostLike.post_id == PostModel.id)
            .filter(PostModel.owner_id == current_user.id)
            .count()
        )

        # ===============================
        # 📌 3) 댓글 (내 게시글에 달린 댓글 총 개수)
        # ===============================
        total_comments_received = (
            db.query(Comment)
            .join(PostModel, Comment.post_id == PostModel.id)
            .filter(PostModel.owner_id == current_user.id)
            .count()
        )

        # ===============================
        # 📌 4) 팔로워 (전체)
        # ===============================
        total_followers = db.query(Follow).filter(
            Follow.following_id == current_user.id
        ).count()

        
        
        # ===============================
        # 📌 알림 5개
        # ===============================
        recent_notifications = (
            db.query(Notification)
            .filter(Notification.user_id == current_user.id)
            .order_by(Notification.created_at.desc())
            .limit(5)
            .all()
        )
        
    # 인기 글
    popular_posts = (
        db.query(PostModel, func.count(PostLike.id).label("like_count"))
        .outerjoin(PostLike, PostModel.id == PostLike.post_id)
        .group_by(PostModel.id)
        .order_by(func.count(PostLike.id).desc())
        .limit(5)
        .all()
    )

    notices = [
        "프로필 이미지 적용 완료",
        "게시판 이미지/동영상 업로드",
        "팔로우 기능 완료",
        "실시간 채팅 기능 적용"
    ]

    quotes = [
        "쉬지 않고 노력하면 반드시 보상받는다.",
        "어제보다 더 나은 오늘을 만들어보자.",
        "작은 습관이 큰 변화를 만든다."
    ]

    return templates.TemplateResponse("home.html", {
        "request": request,
        "current_user": current_user,
        "posts": popular_posts,
        "unread_messages": unread_message_count,       # 안 읽은 메시지 총 개수
        "unread_message_users": unread_message_users,  # 안 읽은 메시지 있는 사람 수
        "likes_received": total_likes_received,         # 받은 좋아요 총 수
        "comments_received": total_comments_received,   # 받은 댓글 총 수
        "followers_count": total_followers,             # 팔로워 수
        "recent_notifications": recent_notifications,
        "last_message": last_message,
        "notices": notices,
        "posts_count": posts_count,
        "comments_count": comments_count,
        "quote": secrets.choice(quotes)
    })


# ============================================================
# 게시글 
# ============================================================
@app.get("/posts")
def post_list(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    posts = (
        db.query(PostModel)
        .order_by(PostModel.created_at.desc())
        .all()
    )

    return templates.TemplateResponse("posts.html", {
        "request": request,
        "posts": posts,
        "current_user": current_user
    })

# ============================================================
# 게시글 작성
# ============================================================
@app.get("/posts/create")
def create_post_page(request: Request, current_user=Depends(get_current_user)):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    return templates.TemplateResponse("post_create.html", {
        "request": request,
        "current_user": current_user
    })

@app.post("/posts/create")
async def create_post_action(
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    files: List[UploadFile] = File([]),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    post = PostModel(title=title, content=content, owner_id=current_user.id)
    db.add(post)
    db.commit()
    db.refresh(post)

    upload_dir = Path(f"static/uploads/posts/{post.id}")
    upload_dir.mkdir(parents=True, exist_ok=True)

    for f in files:
        if not f.filename:
            continue

        ext = f.filename.split(".")[-1].lower()
        media_type = "image" if ext in ["jpg", "jpeg", "png", "gif"] else (
            "video" if ext in ["mp4", "mov", "avi", "webm"] else None
        )

        if not media_type:
            continue

        filename = f"{post.id}_{secrets.token_hex(6)}.{ext}"
        file_path = upload_dir / filename

        with open(file_path, "wb") as buffer:
            buffer.write(await f.read())

        media = PostMedia(
            post_id=post.id,
            file_path=f"static/uploads/posts/{post.id}/{filename}",
            media_type=media_type
        )
        db.add(media)

    db.commit()
    return RedirectResponse(f"/posts/{post.id}", status_code=303)

# ============================================================
# 게시글 좋아요
# ============================================================
@app.post("/api/posts/{post_id}/like")
def toggle_post_like(
    post_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    post = db.query(PostModel).filter(PostModel.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글 없음")

    existing = db.query(PostLike).filter(
        PostLike.post_id == post_id,
        PostLike.user_id == current_user.id
    ).first()

    if existing:
        # 좋아요 취소
        db.delete(existing)

    else:
        # 좋아요 추가
        db.add(PostLike(post_id=post_id, user_id=current_user.id))

        # 본인 게시글이 아닐 때만 알림 생성
        if post.owner_id != current_user.id:
            notif = Notification(
                user_id = post.owner_id,
                actor_id = current_user.id,
                type = "like",
                post_id = post_id,
                message = f"{current_user.username}님이 회원님의 게시글을 좋아합니다.",
                is_read = False
            )
            db.add(notif)

    db.commit()

    return RedirectResponse(f"/posts/{post_id}", status_code=303)


# ============================================================
# 게시글 상세
# ============================================================
@app.get("/posts/{post_id}")
def post_detail(
    request: Request,
    post_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    post = db.query(PostModel).filter(PostModel.id == post_id).first()
    if not post:
        return templates.TemplateResponse("error_404.html", {"request": request}, status_code=404)

    comments = db.query(Comment).filter(
        Comment.post_id == post_id).order_by(Comment.id.desc()).all()

    liked = False
    if current_user:
        liked = db.query(PostLike).filter(
            PostLike.post_id == post_id,
            PostLike.user_id == current_user.id
        ).first() is not None

    like_count = db.query(PostLike).filter(
        PostLike.post_id == post_id).count()

    medias = db.query(PostMedia).filter(
        PostMedia.post_id == post_id).all()

    return templates.TemplateResponse("post_detail.html", {
        "request": request,
        "post": post,
        "comments": comments,
        "current_user": current_user,
        "liked": liked,
        "like_count": like_count,
        "medias": medias
    })

# ============================================================
# 게시글 수정
# ============================================================
@app.get("/posts/{post_id}/edit")
def edit_post_page(
    request: Request,
    post_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    post = db.query(PostModel).filter(PostModel.id == post_id).first()

    if not post:
        return templates.TemplateResponse("error_404.html", {"request": request}, status_code=404)

    if post.owner_id != current_user.id:
        raise HTTPException(403, "수정 권한 없음")

    medias = db.query(PostMedia).filter(
        PostMedia.post_id == post_id).all()

    return templates.TemplateResponse("post_edit.html", {
        "request": request,
        "post": post,
        "current_user": current_user,
        "medias": medias
    })

@app.post("/posts/{post_id}/edit")
def edit_post_action(
    request: Request,
    post_id: int,
    title: str = Form(...),
    content: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    post = db.query(PostModel).filter(PostModel.id == post_id).first()

    if not post:
        return templates.TemplateResponse("error_404.html", {"request": request}, status_code=404)

    if post.owner_id != current_user.id:
        raise HTTPException(403, "수정 권한 없음")

    post.title = title
    post.content = content
    db.commit()

    return RedirectResponse(f"/posts/{post_id}", status_code=303)

# ============================================================
# 미디어 삭제
# ============================================================
@app.post("/posts/{post_id}/media/{media_id}/delete")
def delete_media(
    post_id: int,
    media_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    media = db.query(PostMedia).filter(PostMedia.id == media_id).first()
    if not media:
        raise HTTPException(404, "파일 없음")

    post = db.query(PostModel).filter(PostModel.id == media.post_id).first()
    if post.owner_id != current_user.id:
        raise HTTPException(403, "삭제 권한 없음")

    # 파일 삭제
    file_path = Path(media.file_path)
    if file_path.exists():
        file_path.unlink()

    db.delete(media)
    db.commit()

    return RedirectResponse(f"/posts/{post_id}/edit", status_code=303)

# ============================================================
# 게시글 삭제
# ============================================================
@app.post("/posts/{post_id}/delete")
def delete_post_action(
    post_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    post = db.query(PostModel).filter(PostModel.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글 없음")

    if post.owner_id != current_user.id:
        raise HTTPException(403, "삭제 권한 없음")

    db.delete(post)
    db.commit()
    return RedirectResponse("/posts", status_code=303)

# ============================================================
# 댓글 기능
# ============================================================
@app.post("/comments/create")
def create_comment(
    post_id: int = Form(...),
    content: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    # 댓글 저장
    new_comment = Comment(
        content=content,
        post_id=post_id,
        user_id=current_user.id
    )
    db.add(new_comment)

    # 알림 생성
    post = db.query(PostModel).filter(PostModel.id == post_id).first()
    if post.owner_id != current_user.id:
        db.add(Notification(
            user_id = post.owner_id,
            actor_id = current_user.id,
            type = "comment",
            post_id = post_id,
            message = f"{current_user.username}님이 댓글을 남겼습니다.",
            is_read = False
        ))

    db.commit()  # ⭐ 한 번만 commit!

    return RedirectResponse(f"/posts/{post_id}", status_code=303)


@app.get("/comments/{comment_id}/edit")
def edit_comment_page(
    request: Request,
    comment_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment or comment.user_id != current_user.id:
        raise HTTPException(403, "수정 권한 없음")

    return templates.TemplateResponse("comment_edit.html", {
        "request": request,
        "comment": comment
    })

@app.post("/comments/{comment_id}/edit")
def edit_comment_action(
    comment_id: int,
    content: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment or comment.user_id != current_user.id:
        raise HTTPException(403, "권한 없음")

    comment.content = content
    db.commit()
    return RedirectResponse(f"/posts/{comment.post_id}", status_code=303)

@app.post("/comments/{comment_id}/delete")
def delete_comment_action(
    comment_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment or comment.user_id != current_user.id:
        raise HTTPException(403, "삭제 권한 없음")

    post_id = comment.post_id
    db.delete(comment)
    db.commit()

    return RedirectResponse(f"/posts/{post_id}", status_code=303)

# ============================================================
# 사용자 검색
# ============================================================
@app.get("/profile_search")
def profile_search(
    request: Request,
    username: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    query = username

    # 1) 사용자 검색
    target_user = (
        db.query(User)
        .filter(
            or_(
                User.username == query,
                User.nickname == query
            )
        )
        .first()
    )

    # 2) 사용자 없음 → 바로 return
    if not target_user:
        return templates.TemplateResponse(
            "profile_search.html",
            {
                "request": request,
                "current_user": current_user,
                "target_user": None,
                "search_username": username,
                "top_liked_posts": [],
                "latest_posts": [],
            }
        )

    # 3) 좋아요 많은 게시글 (Top 5)
    raw_top = (
        db.query(PostModel, func.count(PostLike.id).label("like_count"))
        .outerjoin(PostLike, PostModel.id == PostLike.post_id)
        .filter(PostModel.owner_id == target_user.id)
        .group_by(PostModel.id)
        .order_by(func.count(PostLike.id).desc())
        .limit(5)
        .all()
    )

    # ⭐ Row(PostModel, like_count) → dict로 변환
    top_liked_posts = []
    for row in raw_top:
        post, like_count = row
        top_liked_posts.append({
            "id": post.id,
            "title": post.title,
            "content": post.content,
            "created_at": post.created_at,
            "like_count": like_count
        })

    # 4) 최신 게시글 (Latest 10)
    latest_posts = [
        {
            "id": p.id,
            "title": p.title,
            "content": p.content,
            "created_at": p.created_at
        }
        for p in db.query(PostModel)
            .filter(PostModel.owner_id == target_user.id)
            .order_by(PostModel.created_at.desc())
            .limit(10)
            .all()
    ]

    # 5) 팔로워 / 팔로잉
    follower_count = (
        db.query(func.count(Follow.id))
        .filter(Follow.following_id == target_user.id)
        .scalar()
    )
    following_count = (
        db.query(func.count(Follow.id))
        .filter(Follow.follower_id == target_user.id)
        .scalar()
    )

    # 6) 팔로잉 여부
    is_following = False
    if current_user:
        is_following = (
            db.query(Follow)
            .filter(
                Follow.follower_id == current_user.id,
                Follow.following_id == target_user.id,
            )
            .first()
            is not None
        )

    # 7) 템플릿 렌더링
    return templates.TemplateResponse(
        "profile_search.html",
        {
            "request": request,
            "current_user": current_user,
            "target_user": target_user,
            "search_username": username,
            "follower_count": follower_count,
            "following_count": following_count,
            "top_liked_posts": top_liked_posts,
            "latest_posts": latest_posts,
            "is_following": is_following,
        }
    )

# ============================================================
#마이페이지
# ============================================================
@app.post("/follow/{user_id}")
def follow_action(
    user_id: int,
    search: str = Form(None),   # ⭐ None으로 설정 (공백 문제 해결)
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):

    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(404, "사용자를 찾을 수 없습니다.")

    # 팔로우 체크
    existing = db.query(Follow).filter(
        Follow.follower_id == current_user.id,
        Follow.following_id == user_id
    ).first()

    if existing:
        db.delete(existing)
    else:
        db.add(Follow(follower_id=current_user.id, following_id=user_id))

    # ⭐ 팔로우 알림
    if not existing and target.id != current_user.id:
        db.add(Notification(
            user_id = target.id,
            actor_id = current_user.id,
            type = "follow",
            message = f"{current_user.username}님이 회원님을 팔로우하기 시작했습니다.",
            is_read = False
        ))
    db.commit()

    

    # ⭐ 검색에서 온 경우: 검색 페이지 유지
    if search:
        return RedirectResponse(f"/profile_search?username={search}", status_code=303)

    # ⭐ 아니라면 프로필 페이지로
    return RedirectResponse(f"/profile/{user_id}", status_code=303)

# ============================================================
#내가작성한게시물
# ============================================================
@app.get("/mypage/posts")
def mypage_posts(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    posts = db.query(PostModel)\
        .filter(PostModel.owner_id == current_user.id)\
        .order_by(PostModel.id.desc())\
        .all()

    return templates.TemplateResponse("mypage_posts.html", {
        "request": request,
        "posts": posts,
        "current_user": current_user
    })

# ============================================================
#내가쓴 댓글
# ============================================================
@app.get("/mypage/comments")
def mypage_comments(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    comments = db.query(Comment)\
        .filter(Comment.user_id == current_user.id)\
        .order_by(Comment.id.desc())\
        .all()

    return templates.TemplateResponse("mypage_comments.html", {
        "request": request,
        "comments": comments,
        "current_user": current_user
    })


# ============================================================
#내가 누른 게시물
# ============================================================
@app.get("/mypage/likes")
def mypage_likes(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    likes = db.query(PostLike)\
        .filter(PostLike.user_id == current_user.id)\
        .all()

    posts = [
        db.query(PostModel).filter(PostModel.id == like.post_id).first()
        for like in likes
    ]

    return templates.TemplateResponse("mypage_likes.html", {
        "request": request,
        "posts": posts,
        "current_user": current_user
    })

# ============================================================
#내가 받은 좋아요 게시물
# ============================================================
@app.get("/mypage/likes_received")
def likes_received(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/login", status_code=302)

    # 내 게시글에 눌린 좋아요 전체
    likes = (
        db.query(PostLike, User, PostModel)
        .join(User, PostLike.user_id == User.id)
        .join(PostModel, PostLike.post_id == PostModel.id)
        .filter(PostModel.owner_id == current_user.id)
        .order_by(PostLike.created_at.desc())
        .all()
    )

    return templates.TemplateResponse("likes_received.html", {
        "request": request,
        "current_user": current_user,
        "likes": likes
    })
# ============================================================
#내가 받은 댓글 리스트
# ============================================================
@app.get("/mypage/comments_received")
def comments_received(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/login", status_code=302)

    # 내 게시글에 달린 댓글
    comments = (
        db.query(Comment, User, PostModel)
        .join(User, Comment.user_id == User.id)
        .join(PostModel, Comment.post_id == PostModel.id)
        .filter(PostModel.owner_id == current_user.id)
        .order_by(Comment.created_at.desc())
        .all()
    )

    return templates.TemplateResponse("comments_received.html", {
        "request": request,
        "current_user": current_user,
        "comments": comments
    })

# ============================================================

# ============================================================
@app.get("/profile/{user_id}")
def profile_by_id(
    request: Request,
    user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):

    target_user = db.query(User).filter(User.id == user_id).first()

    if not target_user:
        return templates.TemplateResponse(
            "profile_search.html",
            {
                "request": request,
                "current_user": current_user,
                "target_user": None,
                "search_username": None,
                "top_liked_posts": [],
                "latest_posts": [],
            }
        )

    # 좋아요 많은 게시글 (Top 5)
    raw_top = (
        db.query(PostModel, func.count(PostLike.id).label("like_count"))
        .outerjoin(PostLike, PostModel.id == PostLike.post_id)
        .filter(PostModel.owner_id == target_user.id)
        .group_by(PostModel.id)
        .order_by(func.count(PostLike.id).desc())
        .limit(5)
        .all()
    )

    top_liked_posts = []
    for row in raw_top:
        post, like_count = row
        top_liked_posts.append({
            "id": post.id,
            "title": post.title,
            "content": post.content,
            "created_at": post.created_at,
            "like_count": like_count
        })

    # 최신 게시글
    latest_posts = [
        {
            "id": p.id,
            "title": p.title,
            "content": p.content,
            "created_at": p.created_at
        }
        for p in db.query(PostModel)
            .filter(PostModel.owner_id == target_user.id)
            .order_by(PostModel.created_at.desc())
            .limit(10)
            .all()
    ]

    follower_count = db.query(Follow).filter(Follow.following_id == target_user.id).count()
    following_count = db.query(Follow).filter(Follow.follower_id == target_user.id).count()

    is_following = False
    if current_user:
        is_following = db.query(Follow).filter(
            Follow.follower_id == current_user.id,
            Follow.following_id == target_user.id
        ).first() is not None

    return templates.TemplateResponse(
        "profile_search.html",
        {
            "request": request,
            "current_user": current_user,
            "target_user": target_user,
            "follower_count": follower_count,
            "following_count": following_count,
            "top_liked_posts": top_liked_posts,
            "latest_posts": latest_posts,
            "search_username": target_user.username,
            "is_following": is_following
        }
    )


# ============================================================
# 마이페이지
# ============================================================
@app.get("/mypage")
def mypage(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    posts_count = db.query(PostModel).filter(PostModel.owner_id == current_user.id).count()
    comments_count = db.query(Comment).filter(Comment.user_id == current_user.id).count()
    likes_count = db.query(PostLike).filter(PostLike.user_id == current_user.id).count()

    # 🔥 팔로워 수
    follower_count = db.query(Follow).filter(
        Follow.following_id == current_user.id
    ).count()

    # 🔥 내가 팔로우한 수
    following_count = db.query(Follow).filter(
        Follow.follower_id == current_user.id
    ).count()

    return templates.TemplateResponse("mypage.html", {
        "request": request,
        "current_user": current_user,
        "posts_count": posts_count,
        "comments_count": comments_count,
        "likes_count": likes_count,

        # 🔥 템플릿으로 전달
        "follower_count": follower_count,
        "following_count": following_count
    })

# ============================================================
# 닉네임변경페이지
# ============================================================
@app.get("/mypage/nickname-edit")
def nickname_edit_page(
    request: Request,
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    return templates.TemplateResponse("nickname_edit.html", {
        "request": request,
        "current_user": current_user
    })

# ============================================================
# 닉네임변경처리
# ============================================================
@app.post("/mypage/nickname-edit")
def nickname_edit_action(
    request: Request,
    nickname: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    # 닉네임 중복 확인
    exists = db.query(User).filter(User.nickname == nickname).first()
    if exists:
        return templates.TemplateResponse("nickname_edit.html", {
            "request": request,
            "current_user": current_user,
            "error": "이미 존재하는 닉네임입니다."
        })

    current_user.nickname = nickname
    db.commit()

    return RedirectResponse("/mypage", status_code=303)


# ============================================================
# 프로필 이미지 업로드
# ============================================================
@app.post("/mypage/profile-image")
async def upload_profile_image(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    ext = file.filename.split(".")[-1].lower()
    if ext not in ["jpg", "jpeg", "png", "gif"]:
        return templates.TemplateResponse("mypage.html", {
            "request": request,
            "current_user": current_user,
            "error": "이미지 파일만 업로드 가능합니다."
        })

    upload_dir = Path("static/uploads/profile")
    upload_dir.mkdir(parents=True, exist_ok=True)

    new_filename = f"profile_{current_user.id}.{ext}"
    file_path = upload_dir / new_filename

    with open(file_path, "wb") as buffer:
        buffer.write(await file.read())

    current_user.profile_image = new_filename
    db.commit()

    return RedirectResponse("/mypage", status_code=303)

# ============================================================
# 마이페이지 팔로워
# ============================================================
@app.get("/mypage/followers")
def my_followers(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    followers = (
        db.query(User)
        .join(Follow, Follow.follower_id == User.id)
        .filter(Follow.following_id == current_user.id)
        .all()
    )

    return templates.TemplateResponse("follow_list.html", {
        "request": request,
        "current_user": current_user,
        "title": "내 팔로워",
        "users": followers
    })

# ============================================================
# 마이페이지 팔로윙
# ============================================================
@app.get("/mypage/following")
def my_following(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    following = (
        db.query(User)
        .join(Follow, Follow.following_id == User.id)
        .filter(Follow.follower_id == current_user.id)
        .all()
    )

    return templates.TemplateResponse("follow_list.html", {
        "request": request,
        "current_user": current_user,
        "title": "내가 팔로잉 맺은 사람",
        "users": following
    })

# ============================================================
# 나를 팔로우 한사람들
# ============================================================
@app.get("/mypage/followers")
def followers_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/login", status_code=302)

    followers = (
        db.query(Follow, User)
        .join(User, Follow.follower_id == User.id)
        .filter(Follow.following_id == current_user.id)
        .order_by(Follow.created_at.desc())
        .all()
    )

    return templates.TemplateResponse("followers.html", {
        "request": request,
        "current_user": current_user,
        "followers": followers
    })


# ============================================================
# WebSocket - 채팅
# ============================================================
@app.websocket("/ws/chat/{room_id}/{user_id}")
async def chat_websocket(ws: WebSocket, room_id: str, user_id: int):
    await ws.accept()

    # 방에 참가시키기
    async with active_rooms_lock:
        if room_id not in active_rooms:
            active_rooms[room_id] = []
        active_rooms[room_id].append(ws)

    try:
        while True:
            data = await ws.receive_json()

            # 읽음 이벤트
            if data.get("type") == "read":
                db = SessionLocal()
                try:
                    db.query(Message).filter(
                        Message.room_id == room_id,
                        Message.receiver_id == user_id,
                        Message.is_read == 0
                    ).update({Message.is_read: 1})
                    db.commit()
                finally:
                    db.close()

                # 상대방에게 읽음 이벤트 브로드캐스트
                read_msg = {
                    "type": "read",
                    "reader": user_id,
                    "room_id": room_id
                }
                async with active_rooms_lock:
                    for socket in active_rooms[room_id]:
                        await socket.send_json(read_msg)

                continue

            # 일반 메시지
            text = data.get("content", "")
            msg_type = data.get("msg_type", "text")
            file_path = data.get("file_path")
            receiver_id = int(data.get("receiver_id"))

            # DB 저장
            db = SessionLocal()
            try:
                new_msg = Message(
                    room_id=room_id,
                    sender_id=user_id,
                    receiver_id=receiver_id,
                    content=text if msg_type == "text" else "",
                    msg_type=msg_type,
                    file_path=file_path,
                    is_read=0
                )
                db.add(new_msg)
                db.commit()
                db.refresh(new_msg)

                send_data = {
                    "type": "message",
                    "sender": user_id,
                    "receiver": receiver_id,
                    "content": text,
                    "msg_type": msg_type,
                    "file_path": file_path,
                    "created_at": new_msg.created_at.isoformat()
                }

                # 방에 있는 모든 유저에게 전달
                async with active_rooms_lock:
                    for socket in active_rooms[room_id]:
                        await socket.send_json(send_data)

            finally:
                db.close()

    except WebSocketDisconnect:
        async with active_rooms_lock:
            active_rooms[room_id].remove(ws)
            if not active_rooms[room_id]:
                del active_rooms[room_id]


# ============================================================
# 파일 업로드 (이미지 + 동영상 지원)
# ============================================================
@app.post("/upload/chatfile/{room_id}")
async def upload_chat_file(room_id: str, file: UploadFile = File(...)):
    os.makedirs("static/chat", exist_ok=True)

    save_path = f"static/chat/{room_id}_{file.filename}"
    with open(save_path, "wb") as f:
        f.write(await file.read())

    # 메시지 타입 판별
    if "image" in file.content_type:
        msg_type = "image"
    elif "video" in file.content_type:
        msg_type = "video"
    else:
        msg_type = "file"

    return {
        "file_path": f"/{save_path}",
        "msg_type": msg_type
    }

# ============================================================
# 채팅방 목록
# ============================================================
@app.get("/chat_list")
def chat_list(
    request: Request,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    me = current_user.id

    rooms = db.query(Message.room_id).filter(
        (Message.sender_id == me) | (Message.receiver_id == me)
    ).distinct().all()

    room_list = []

    for r in rooms:
        room_id = r[0]

        last_msg = db.query(Message).filter(
            Message.room_id == room_id
        ).order_by(Message.created_at.desc()).first()

        if not last_msg:
            continue

        a, b = room_id.split("_")
        other_id = int(a) if int(a) != me else int(b)

        # 🔥 핵심: other_user를 조회
        other_user = db.query(User).filter(User.id == other_id).first()
        
        # 🔥 상대방이 존재하지 않는 폐기된 방은 건너뛰기
        if not other_user:
            continue  # ← 이거 없으면 /chat/None 계속 뜬다!!!

        unread = db.query(Message).filter(
            Message.room_id == room_id,
            Message.receiver_id == me,
            Message.is_read == 0
        ).count()

        room_list.append({
            "room_id": room_id,
            "other_user": other_user,
            "last_msg": last_msg,
            "unread": unread
        })

    return templates.TemplateResponse("chat_list.html", {
        "request": request,
        "room_list": room_list,
        "current_user": current_user
    })

# ============================================================
# 채팅방 이동
# ============================================================
@app.get("/chat/{target_id}")
def chat_room(
    request: Request,
    target_id: str,   # ← ★ int → str 로 변경 ★
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):

    # 🔥 target_id가 숫자가 아니면 무조건 리다이렉트
    if not target_id.isdigit():
        return RedirectResponse("/chat_list", status_code=302)

    target_id = int(target_id)

    me = current_user.id
    target_user = db.query(User).filter(User.id == target_id).first()

    if not target_user:
        return RedirectResponse("/chat_list", status_code=302)

    room_id = f"{min(me, target_id)}_{max(me, target_id)}"

    messages = db.query(Message).filter(
        Message.room_id == room_id
    ).order_by(Message.created_at.asc()).all()

    # 읽음 처리
    for m in messages:
        if m.receiver_id == me and m.is_read == 0:
            m.is_read = 1
    db.commit()

    # 목록 준비
    chat_list = []
    all_msgs = db.query(Message).filter(
        (Message.sender_id == me) | (Message.receiver_id == me)
    ).all()

    last_map = {}
    for m in all_msgs:
        last_map[m.room_id] = m

    for rid, last_m in last_map.items():
        u1, u2 = rid.split("_")
        other_id = int(u2) if int(u1) == me else int(u1)
        other_user = db.query(User).filter(User.id == other_id).first()
        if not other_user:
            continue

        unread = db.query(Message).filter(
            Message.room_id == rid,
            Message.receiver_id == me,
            Message.is_read == 0
        ).count()

        chat_list.append({
            "user": other_user,
            "last_message": last_m.content or "[파일]",
            "unread": unread
        })

    return templates.TemplateResponse("chat.html", {
        "request": request,
        "room_id": room_id,
        "current_user": current_user,
        "target_user": target_user,
        "messages": messages,
        "chat_list": chat_list
    })


# ============================================================
# 알림 목록 페이지
# ============================================================
@app.get("/notifications")
def notifications_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    notices = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )

    return templates.TemplateResponse("notifications.html", {
        "request": request,
        "current_user": current_user,
        "notices": notices
    })


# ============================================================
# 알림 읽음 처리
# ============================================================
@app.post("/notifications/read/{notif_id}")
def read_notification(
    notif_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    notif = db.query(Notification).filter(Notification.id == notif_id).first()

    if not notif or notif.user_id != current_user.id:
        raise HTTPException(403, "권한 없음")

    notif.is_read = True
    db.commit()

    if notif.post_id:
        return RedirectResponse(f"/posts/{notif.post_id}", status_code=303)

    return RedirectResponse("/notifications", status_code=303)

@app.get("/mypage/comments")
def mypage_comments(
    request: Request,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    # 내가 작성한 댓글 목록
    comments = db.query(Comment).filter(
        Comment.user_id == current_user.id
    ).order_by(Comment.created_at.desc()).all()

    # 댓글이 달린 게시글 ID만 추출 (중복 제거)
    post_ids = list({c.post_id for c in comments})

    # 해당 게시글 전체 조회
    posts = db.query(PostModel).filter(PostModel.id.in_(post_ids)).all()

    return templates.TemplateResponse("mypage_comments.html", {
        "request": request,
        "current_user": current_user,
        "comments": comments,
        "posts": posts  
    })




# ============================================================
# Debug Media
# ============================================================
@app.get("/debug/media")
def debug_media(db: Session = Depends(get_db)):
    rows = db.query(PostMedia).all()
    return [
        {
            "id": m.id,
            "post_id": m.post_id,
            "file_path": m.file_path,
            "media_type": m.media_type
        }
        for m in rows
    ]

# ============================================================
# Error 404
# ============================================================
from starlette.exceptions import HTTPException as StarletteHTTPException

@app.exception_handler(404)
def not_found(request: Request, exc: StarletteHTTPException):
    return templates.TemplateResponse("error_404.html", {"request": request}, status_code=404)

# ============================================================
# 실행
# ============================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=9000)
