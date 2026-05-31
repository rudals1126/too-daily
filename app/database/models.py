from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from app.database.database import Base
from datetime import datetime
from sqlalchemy import func
from sqlalchemy import UniqueConstraint
from app.database.database import engine
from app.database import models

models.Base.metadata.create_all(bind=engine)


# -------------------------------
# USER MODEL
# -------------------------------
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    hashed_password = Column(String, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    # 관계
    posts = relationship("PostModel", back_populates="owner", cascade="all, delete")
    comments = relationship("Comment", back_populates="user", cascade="all, delete")
    logins = relationship("LoginHistory", back_populates="user", cascade="all, delete")

    # 좋아요 관계
    post_likes = relationship("PostLike", back_populates="user", cascade="all, delete")
    comment_likes = relationship("CommentLike", back_populates="user", cascade="all, delete")

    nickname = Column(String(50), nullable=True)

    # ---------------------------
    # 🔥 FOLLOW 관계 추가 (이 위치!)
    # ---------------------------
    following_list = relationship(
        "Follow",
        foreign_keys="Follow.follower_id",
        cascade="all, delete"
    )

    follower_list = relationship(
        "Follow",
        foreign_keys="Follow.following_id",
        cascade="all, delete"
    )
    # ---------------------------

    profile_image = Column(String, nullable=True)


# -------------------------------
# LOGIN HISTORY
# -------------------------------
class LoginHistory(Base):
    __tablename__ = "login_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    login_time = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="logins")


# -------------------------------
# POST MODEL
# -------------------------------
class PostModel(Base):
    __tablename__ = "posts"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    owner_id = Column(Integer, ForeignKey("users.id"))

    owner = relationship("User", back_populates="posts")
    comments = relationship("Comment", back_populates="post", cascade="all, delete")

    # 좋아요 관계
    likes = relationship("PostLike", back_populates="post", cascade="all, delete")

    media = relationship("PostMedia", back_populates="post", cascade="all, delete")
    



# -------------------------------
# COMMENT MODEL
# -------------------------------
class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, index=True)
    content = Column(Text, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    post_id = Column(Integer, ForeignKey("posts.id"))
    user_id = Column(Integer, ForeignKey("users.id"))

    post = relationship("PostModel", back_populates="comments")
    user = relationship("User", back_populates="comments")

    # 좋아요 관계
    likes = relationship("CommentLike", back_populates="comment", cascade="all, delete")


# -------------------------------
# POST LIKE MODEL
# -------------------------------
class PostLike(Base):
    __tablename__ = "post_likes"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("posts.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

    post = relationship("PostModel", back_populates="likes")
    user = relationship("User", back_populates="post_likes")


# -------------------------------
# COMMENT LIKE MODEL
# -------------------------------
class CommentLike(Base):
    __tablename__ = "comment_likes"

    id = Column(Integer, primary_key=True, index=True)
    comment_id = Column(Integer, ForeignKey("comments.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

    comment = relationship("Comment", back_populates="likes")
    user = relationship("User", back_populates="comment_likes")

    # -------------------------------
# POST MEDIA MODEL (이미지/동영상)
# -------------------------------
class PostMedia(Base):
    __tablename__ = "post_media"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("posts.id"))

    file_path = Column(String, nullable=False)     # 저장된 파일 경로
    media_type = Column(String, nullable=False)    # image / video

    created_at = Column(DateTime, default=datetime.utcnow)

    # 관계
    post = relationship("PostModel", back_populates="media")

class Follow(Base):
    __tablename__ = "follows"

    id = Column(Integer, primary_key=True, index=True)
    follower_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    following_id = Column(Integer, ForeignKey("users.id"), nullable=False)


    created_at = Column(DateTime, default=func.now())

    follower = relationship(
        "User",
        foreign_keys=[follower_id],
        overlaps="following_list"
    )
    
    following = relationship(
        "User",
        foreign_keys=[following_id],
        overlaps="follower_list"
    )

    __table_args__ = (
        UniqueConstraint("follower_id", "following_id", name="unique_follow"),
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(String, index=True)
    sender_id = Column(Integer, ForeignKey("users.id"))
    receiver_id = Column(Integer, ForeignKey("users.id"))
    content = Column(Text)
    msg_type = Column(String, default="text")
    file_path = Column(Text)
    is_read = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())

    # 🔥 추가
    sender = relationship("User", foreign_keys=[sender_id])
    receiver = relationship("User", foreign_keys=[receiver_id])


class Notification(Base):
    __tablename__ = "notifications"  # 알림 테이블 이름

    id = Column(Integer, primary_key=True, index=True)

    # 알림 받는 사람 (예: 내 게시글에 좋아요/댓글 받은 나)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # 행동한 사람 (예: 좋아요/댓글 누른 사람)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # 알림 타입: "like", "comment", "follow" 같은 문자열로 사용
    type = Column(String(20), nullable=False)

    # 어떤 게시글에 대한 알림인지 (팔로우 알림이면 null 가능)
    post_id = Column(Integer, nullable=True)

    # 화면에 보여줄 짧은 메시지
    message = Column(String(255), nullable=False)

    # 읽음 여부
    is_read = Column(Boolean, default=False)

    # 생성 시간
    created_at = Column(DateTime, default=datetime.utcnow)

    # (옵션) 관계 설정 - 필요 없으면 안 써도 됨
    user = relationship("User", foreign_keys=[user_id])
    actor = relationship("User", foreign_keys=[actor_id])
