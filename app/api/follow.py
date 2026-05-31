from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.database.models import User, Follow
from app.api.users import get_current_user

router = APIRouter(prefix="/follow", tags=["Follow"])

# 팔로우하기
@router.post("/{user_id}")
def follow_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    if current_user.id == user_id:
        raise HTTPException(400, "자기 자신은 팔로우할 수 없습니다.")

    exists = db.query(Follow).filter(
        Follow.follower_id == current_user.id,
        Follow.following_id == user_id
    ).first()

    if exists:
        return RedirectResponse(f"/profile/{user_id}", status_code=303)

    new_follow = Follow(
        follower_id=current_user.id,
        following_id=user_id
    )

    db.add(new_follow)
    db.commit()

    return RedirectResponse(f"/profile/{user_id}", status_code=303)


# 언팔로우
@router.post("/{user_id}/unfollow")
def unfollow_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not current_user:
        return RedirectResponse("/user/login", status_code=303)

    follow = db.query(Follow).filter(
        Follow.follower_id == current_user.id,
        Follow.following_id == user_id
    ).first()

    if follow:
        db.delete(follow)
        db.commit()

    return RedirectResponse(f"/profile/{user_id}", status_code=303)
