from fastapi import APIRouter, Depends, HTTPException, status, Form
from sqlalchemy.orm import Session
from typing import List
from fastapi import Request

from app.database import models, schemas
from app.database.database import get_db
from app.api.users import get_current_user
from fastapi.responses import RedirectResponse
from app.database.models import User, PostModel, Follow
from app.api.users import get_current_user
from fastapi.templating import Jinja2Templates
templates = Jinja2Templates(directory="templates")

router = APIRouter(
    prefix="/api/posts",
    tags=["Posts API"]
)


# -------------------------------------------------------------------
# 📌 게시글 목록 조회 API
# -------------------------------------------------------------------
@router.get("/", response_model=List[schemas.PostOut])
def get_posts(
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 20
):
    posts = (
        db.query(models.PostModel)
        .order_by(models.PostModel.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return posts


# -------------------------------------------------------------------
# 📌 게시글 생성 API (Form 지원)
# -------------------------------------------------------------------
@router.post("/", response_model=schemas.PostOut)
def create_post_api(
    title: str = Form(...),
    content: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        raise HTTPException(401, "로그인이 필요합니다.")

    new_post = models.PostModel(
        title=title,
        content=content,
        owner_id=current_user.id
    )

    db.add(new_post)
    db.commit()
    db.refresh(new_post)

    return new_post


# -------------------------------------------------------------------
# 📌 게시글 단일 조회
# -------------------------------------------------------------------
@router.get("/{post_id}", response_model=schemas.PostOut)
def get_post_api(post_id: int, db: Session = Depends(get_db)):
    post = db.query(models.PostModel).filter(models.PostModel.id == post_id).first()

    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다.")

    return post


# -------------------------------------------------------------------
# 📌 게시글 수정 API
# -------------------------------------------------------------------
@router.put("/{post_id}", response_model=schemas.PostOut)
def update_post_api(
    post_id: int,
    post_data: schemas.PostCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    post = db.query(models.PostModel).filter(models.PostModel.id == post_id).first()

    if not post:
        raise HTTPException(404, "게시글 없음")

    if post.owner_id != current_user.id:
        raise HTTPException(403, "수정 권한 없음")

    post.title = post_data.title
    post.content = post_data.content
    db.commit()
    db.refresh(post)

    return post


# -------------------------------------------------------------------
# 📌 게시글 삭제 API
# -------------------------------------------------------------------
@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post_api(
    post_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    post = db.query(models.PostModel).filter(models.PostModel.id == post_id).first()

    if not post:
        raise HTTPException(404, "게시글 없음")

    if post.owner_id != current_user.id:
        raise HTTPException(403, "삭제 권한 없음")

    db.delete(post)
    db.commit()
    return


# ===================================================================
# ❤️ 좋아요 토글 API (JSON)
# ===================================================================
@router.post("/{post_id}/like")
def toggle_post_like(
    post_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):

    if not current_user:
        raise HTTPException(401, "로그인이 필요합니다.")

    post = db.query(models.PostModel).filter(models.PostModel.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다.")

    existing_like = db.query(models.PostLike).filter(
        models.PostLike.post_id == post_id,
        models.PostLike.user_id == current_user.id
    ).first()

    # 좋아요 취소
    if existing_like:
        db.delete(existing_like)
        db.commit()
        return RedirectResponse(f"/posts/{post_id}", status_code=303)

    # 좋아요 추가
    new_like = models.PostLike(
        post_id=post_id,
        user_id=current_user.id
    )
    db.add(new_like)
    db.commit()

    return RedirectResponse(f"/posts/{post_id}", status_code=303)



# -------------------------------------------------------------------
# 📌 좋아요 개수 조회 API
# -------------------------------------------------------------------
@router.get("/{post_id}/likes/count")
def get_post_like_count(post_id: int, db: Session = Depends(get_db)):
    count = db.query(models.PostLike).filter(models.PostLike.post_id == post_id).count()
    return {"post_id": post_id, "likes": count}



# -------------------------------------------------------------------
# 📌 좋아요 개수 조회 API
# -------------------------------------------------------------------
@router.get("/feed")
def feed_page(request: Request, db: Session = Depends(get_db), current_user=Depends(get_current_user)):

    # 내가 팔로우한 사람 ID 리스트
    following_ids = db.query(Follow.following_id).filter(
        Follow.follower_id == current_user.id
    )

    # 팔로우한 사람 게시글만 가져오기
    posts = db.query(PostModel).filter(
        PostModel.user_id.in_(following_ids)
    ).order_by(PostModel.created_at.desc()).all()

    return templates.TemplateResponse("feed.html", {
        "request": request,
        "posts": posts,
        "current_user": current_user
    })
