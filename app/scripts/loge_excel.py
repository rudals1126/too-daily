import pandas as pd
from openpyxl import load_workbook
from datetime import datetime
import os

from app.core.utils import hash_password, verify_password

# ======================================================
# 엑셀 파일 경로
# ======================================================
EXCEL_PATH = "C:\\pro\\data_log.xlsx"


# ======================================================
# 1. 엑셀 초기화
# ======================================================
def init_excel():
    """엑셀 파일 및 시트 생성"""

    # 파일이 없으면 생성
    if not os.path.exists(EXCEL_PATH):
        with pd.ExcelWriter(EXCEL_PATH, engine="openpyxl") as writer:
            pd.DataFrame(columns=["id", "username", "email", "password", "created_at"]).to_excel(
                writer, sheet_name="Users", index=False
            )
            pd.DataFrame(columns=["id", "user_id", "login_time"]).to_excel(
                writer, sheet_name="LoginHistory", index=False
            )
            pd.DataFrame(columns=["id", "post_id", "user_id", "content", "create_date"]).to_excel(
                writer, sheet_name="Comments", index=False
            )
        return

    # 파일은 있지만 시트가 없을 경우 생성
    try:
        workbook = load_workbook(EXCEL_PATH)
        sheets = workbook.sheetnames
        workbook.close()
    except Exception:
        print("엑셀 파일 오류, 재생성 필요")
        return

    with pd.ExcelWriter(EXCEL_PATH, mode="a", engine="openpyxl", if_sheet_exists="overlay") as writer:
        if "Users" not in sheets:
            pd.DataFrame(columns=["id", "username", "email", "password", "created_at"]).to_excel(
                writer, sheet_name="Users", index=False
            )
        if "LoginHistory" not in sheets:
            pd.DataFrame(columns=["id", "user_id", "login_time"]).to_excel(
                writer, sheet_name="LoginHistory", index=False
            )
        if "Comments" not in sheets:
            pd.DataFrame(columns=["id", "post_id", "user_id", "content", "create_date"]).to_excel(
                writer, sheet_name="Comments", index=False
            )


# ======================================================
# 2. 사용자 등록
# ======================================================
def register_user(username: str, email: str, password: str):
    """Users 시트에 사용자 등록"""
    df = pd.read_excel(EXCEL_PATH, sheet_name="Users")

    new_id = df["id"].max() + 1 if not df.empty else 1

    new_row = {
        "id": new_id,
        "username": username,
        "email": email,
        "password": hash_password(password),
        "created_at": datetime.now(),
    }

    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)

    with pd.ExcelWriter(EXCEL_PATH, mode="a", engine="openpyxl", if_sheet_exists="replace") as writer:
        df.to_excel(writer, sheet_name="Users", index=False)


# ======================================================
# 3. 로그인 기록 저장
# ======================================================
def save_login_history(user_id: int):
    """LoginHistory 시트에 로그인 기록 저장"""

    try:
        df = pd.read_excel(EXCEL_PATH, sheet_name="LoginHistory")
    except ValueError:
        df = pd.DataFrame(columns=["id", "user_id", "login_time"])

    new_id = df["id"].max() + 1 if not df.empty else 1

    new_row = {
        "id": new_id,
        "user_id": user_id,
        "login_time": datetime.now(),
    }

    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)

    with pd.ExcelWriter(EXCEL_PATH, mode="a", engine="openpyxl", if_sheet_exists="replace") as writer:
        df.to_excel(writer, sheet_name="LoginHistory", index=False)


# ======================================================
# 4. 댓글 기록 저장
# ======================================================
def add_comment(post_id: int, user_id: int, content: str):
    """댓글을 Comments 시트에 저장"""

    try:
        df = pd.read_excel(EXCEL_PATH, sheet_name="Comments")
    except ValueError:
        df = pd.DataFrame(columns=["id", "post_id", "user_id", "content", "create_date"])

    new_id = df["id"].max() + 1 if not df.empty else 1

    new_row = {
        "id": new_id,
        "post_id": post_id,
        "user_id": user_id,
        "content": content,
        "create_date": datetime.now(),
    }

    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)

    with pd.ExcelWriter(EXCEL_PATH, mode="a", engine="openpyxl", if_sheet_exists="replace") as writer:
        df.to_excel(writer, sheet_name="Comments", index=False)


# ======================================================
# 5. 사용자 안전 삭제 (회원 + 로그인 기록 + 댓글 기록)
# ======================================================
def delete_user_safe(username: str, email: str, password: str):
    """엑셀 데이터에서 유저 관련 기록 전체 삭제"""

    df_users = pd.read_excel(EXCEL_PATH, sheet_name="Users")

    target = df_users[(df_users["username"] == username) & (df_users["email"] == email)]

    if target.empty:
        raise ValueError("사용자 없음")

    user_id = target.iloc[0]["id"]
    saved_hash = target.iloc[0]["password"]

    if not verify_password(password, saved_hash):
        raise ValueError("비밀번호 불일치")

    # Users 삭제
    df_users = df_users[df_users["id"] != user_id]

    # Login 기록 삭제
    try:
        df_login = pd.read_excel(EXCEL_PATH, sheet_name="LoginHistory")
        df_login = df_login[df_login["user_id"] != user_id]
    except ValueError:
        df_login = pd.DataFrame(columns=["id", "user_id", "login_time"])

    # 댓글 기록 삭제
    try:
        df_comments = pd.read_excel(EXCEL_PATH, sheet_name="Comments")
        df_comments = df_comments[df_comments["user_id"] != user_id]
    except ValueError:
        df_comments = pd.DataFrame(columns=["id", "post_id", "user_id", "content", "create_date"])

    # 최종 저장
    with pd.ExcelWriter(EXCEL_PATH, mode="a", engine="openpyxl", if_sheet_exists="replace") as writer:
        df_users.to_excel(writer, sheet_name="Users", index=False)
        df_login.to_excel(writer, sheet_name="LoginHistory", index=False)
        df_comments.to_excel(writer, sheet_name="Comments", index=False)

    print(f"[Excel] 사용자 및 기록 삭제 완료: {username}")
