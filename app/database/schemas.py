from pydantic import BaseModel, EmailStr
from datetime import datetime

# =============================
# 1. USER SCHEMAS
# =============================

class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    is_active: bool = True

    class Config:
        from_attributes = True


UserOut = UserResponse


# =============================
# 2. POST SCHEMAS
# =============================

class PostCreate(BaseModel):
    title: str
    content: str


class PostResponse(BaseModel):
    id: int
    title: str
    content: str
    created_at: datetime     # ← 수정됨!
    owner_id: int

    class Config:
        from_attributes = True


PostOut = PostResponse    # ★ FastAPI 반환용 모델


# =============================
# 3. COMMENT SCHEMAS
# =============================

class CommentCreate(BaseModel):
    content: str


class CommentResponse(BaseModel):
    id: int
    post_id: int
    user_id: int
    content: str
    created_at: datetime     # ← 수정됨!

    class Config:
        from_attributes = True


CommentOut = CommentResponse
