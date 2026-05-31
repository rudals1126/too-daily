from fastapi import APIRouter, Depends, HTTPException, status, Form
from sqlalchemy.orm import Session
from typing import List

from app.database import models, schemas
from app.database.database import get_db
from app.api.users import get_current_user

router = APIRouter(
    prefix="/api/posts/{post_id}/comments",
    tags=["Comments API"]
)


# ---------------------------------------
# 댓글 생성 API
# ---------------------------------------
@router.post("/", response_model=schemas.CommentOut, status_code=status.HTTP_201_CREATED)
def create_comment_api(
    post_id: int,
    content: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        raise HTTPException(401, "로그인이 필요합니다.")

    post = db.query(models.PostModel).filter(models.PostModel.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글이 존재하지 않습니다.")

    new_comment = models.Comment(
        content=content,
        post_id=post_id,
        user_id=current_user.id
    )

    db.add(new_comment)
    db.commit()
    db.refresh(new_comment)

    return new_comment


# ---------------------------------------
# 댓글 목록 조회 API
# ---------------------------------------
@router.get("/", response_model=List[schemas.CommentOut])
def get_comments_api(post_id: int, db: Session = Depends(get_db)):
    comments = (
        db.query(models.Comment)
        .filter(models.Comment.post_id == post_id)
        .order_by(models.Comment.created_at.desc())  # ← 수정됨
        .all()
    )
    return comments


# ---------------------------------------
# 댓글 수정 API
# ---------------------------------------
@router.put("/{comment_id}", response_model=schemas.CommentOut)
def update_comment_api(
    post_id: int,
    comment_id: int,
    updated_data: schemas.CommentCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    comment = (
        db.query(models.Comment)
        .filter(
            models.Comment.id == comment_id,
            models.Comment.post_id == post_id
        )
        .first()
    )

    if not comment:
        raise HTTPException(404, "댓글을 찾을 수 없습니다.")

    if comment.user_id != current_user.id:
        raise HTTPException(403, "댓글 수정 권한이 없습니다.")

    comment.content = updated_data.content
    db.commit()
    db.refresh(comment)

    return comment


# ---------------------------------------
# 댓글 삭제 API
# ---------------------------------------
@router.delete("/{comment_id}", status_code=204)
def delete_comment_api(
    post_id: int,
    comment_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    comment = (
        db.query(models.Comment)
        .filter(
            models.Comment.id == comment_id,
            models.Comment.post_id == post_id
        )
        .first()
    )

    if not comment:
        raise HTTPException(404, "댓글이 존재하지 않습니다.")

    if comment.user_id != current_user.id:
        raise HTTPException(403, "댓글 삭제 권한이 없습니다.")

    db.delete(comment)
    db.commit()

    return
