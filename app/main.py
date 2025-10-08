from fastapi import FastAPI, Depends, HTTPException, status, Header, Body
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from typing import Optional
import sqlite3
from .nlu import NLU

# ---------- Global NLU ----------
nlu = None

# ---------- Imports ----------
from .database import (
    init_db,
    get_conn,
    get_chat_history,
    save_chat,
    clear_chat_history,
    save_feedback,
    get_feedback_stats,
    get_failed_queries
)
from .schemas import UserCreate, UserLogin, Token, ProfileUpdate, ProfileOut
from .auth import (
    hash_password,
    verify_password,
    create_access_token,
    decode_token,
    create_reset_token,
    verify_reset_token,
)

# ---------- App Config ----------
app = FastAPI(title="Global Wellness Chatbot - Auth, Profiles & Feedback")

# ✅ Correct CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize DB
init_db()

# ---------- DB Helpers ----------
def get_user_by_email(conn: sqlite3.Connection, email: str):
    cur = conn.execute("SELECT * FROM users WHERE email=?", (email,))
    return cur.fetchone()

def create_user(conn: sqlite3.Connection, email: str, password: str, full_name: Optional[str]):
    password_hash = hash_password(password)
    try:
        with conn:
            conn.execute(
                "INSERT INTO users (email, password_hash, full_name) VALUES (?, ?, ?)",
                (email, password_hash, full_name),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Email already registered.")

def authenticate_user(conn: sqlite3.Connection, email: str, password: str):
    row = get_user_by_email(conn, email)
    if not row:
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    return row

def get_profile(conn: sqlite3.Connection, user_id: int):
    cur = conn.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,))
    return cur.fetchone()

def upsert_profile(conn: sqlite3.Connection, user_id: int, p: ProfileUpdate):
    existing = get_profile(conn, user_id)
    if existing:
        with conn:
            conn.execute(
                """
                UPDATE profiles
                SET age_group=?, language=?, wellness_goals=?, updated_at=CURRENT_TIMESTAMP
                WHERE user_id=?
                """,
                (p.age_group, p.language, p.wellness_goals, user_id),
            )
    else:
        with conn:
            conn.execute(
                """
                INSERT INTO profiles (user_id, age_group, language, wellness_goals)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, p.age_group, p.language, p.wellness_goals),
            )

# ---------- Auth Dependency ----------
def get_current_user(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token.")
    token = authorization.split()[1]
    payload = decode_token(token)
    if not payload or payload.get("purpose") != "access" or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")
    return payload  # contains: {"sub": email, "uid": id, "purpose": "access"}

# ---------- Extra Schemas ----------
class PasswordResetRequest(BaseModel):
    email: EmailStr

class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=6)

# ---------- Feedback Schema ----------
class FeedbackRequest(BaseModel):
    chat_id: Optional[int]
    user_email: Optional[str]
    kb_key: Optional[str]
    feedback: int  # 1 = 👍 , 0 = 👎
    comment: Optional[str] = None

# ---------- Routes ----------
@app.post("/auth/signup", status_code=201)
def signup(user: UserCreate):
    conn = get_conn()
    if get_user_by_email(conn, user.email):
        raise HTTPException(status_code=400, detail="Email already registered.")
    create_user(conn, user.email, user.password, user.full_name)
    return {"message": "Account created. Please sign in."}

@app.post("/auth/login", response_model=Token)
def login(creds: UserLogin):
    conn = get_conn()
    row = authenticate_user(conn, creds.email, creds.password)
    if not row:
        raise HTTPException(status_code=400, detail="Invalid email or password.")
    token = create_access_token({"sub": row["email"], "uid": row["id"]})
    return {"access_token": token, "token_type": "bearer"}

@app.get("/auth/me", response_model=ProfileOut)
def me(user=Depends(get_current_user)):
    conn = get_conn()
    u = get_user_by_email(conn, user["sub"])
    p = get_profile(conn, u["id"])
    profile = {
        "email": u["email"],
        "full_name": u["full_name"],
        "age_group": p["age_group"] if p else None,
        "language": p["language"] if p else None,
        "wellness_goals": p["wellness_goals"] if p else None,
    }
    return profile

@app.put("/profile", response_model=ProfileOut)
def save_profile(update: ProfileUpdate, user=Depends(get_current_user)):
    conn = get_conn()
    u = get_user_by_email(conn, user["sub"])
    upsert_profile(conn, u["id"], update)
    p = get_profile(conn, u["id"])
    return {
        "email": u["email"],
        "full_name": u["full_name"],
        "age_group": p["age_group"],
        "language": p["language"],
        "wellness_goals": p["wellness_goals"],
    }

@app.post("/chat")
def chat_endpoint(payload: dict = Body(...), authorization: Optional[str] = Header(None)):
    """Handles user chat requests and returns bot response."""
    text = payload.get("message") if isinstance(payload, dict) else None
    if not text:
        raise HTTPException(status_code=400, detail="Missing 'message' in body.")

    user_email = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split()[1]
        decoded = decode_token(token)
        if decoded and decoded.get("purpose") == "access":
            user_email = decoded.get("sub")

    result = nlu.analyze(text, user_email=user_email)
    return result

@app.get("/history")
def history(limit: int = 50, user=Depends(get_current_user)):
    """Fetch chat history for logged-in user."""
    conn = get_conn()
    u = get_user_by_email(conn, user["sub"])
    history = get_chat_history(limit=limit, user_email=u["email"])
    return {"history": history}

@app.delete("/history")
def clear_history(user=Depends(get_current_user)):
    """Delete user chat history."""
    deleted = clear_chat_history(user_email=user["sub"])
    return {"deleted": deleted}

# ---------- Feedback Endpoints ----------
@app.post("/feedback")
def submit_feedback(req: FeedbackRequest, authorization: Optional[str] = Header(None)):
    """Save thumbs-up / thumbs-down feedback (comment optional)."""
    try:
        # ✅ Get user_email from token if not provided
        user_email = req.user_email
        if not user_email and authorization and authorization.lower().startswith("bearer "):
            token = authorization.split()[1]
            decoded = decode_token(token)
            if decoded and decoded.get("purpose") == "access":
                user_email = decoded.get("sub")

        feedback_id = save_feedback(
            chat_id=req.chat_id,
            user_email=user_email,
            kb_key=req.kb_key,
            feedback=req.feedback,
            comment=req.comment,
        )
        return {"status": "success", "feedback_id": feedback_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save feedback: {e}")

@app.get("/admin/feedback-stats")
def feedback_stats():
    """Admin: Get 7-day feedback summary for analytics dashboard."""
    try:
        data = get_feedback_stats(days=7)
        return {"status": "ok", "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/admin/failed-queries")
def failed_queries(limit: int = 50):
    """Admin: Get recent user queries with no KB match."""
    try:
        data = get_failed_queries(limit)
        return {"status": "ok", "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---------- 🔁 NEW: KB Reload Endpoint ----------
@app.post("/admin/reload-kb")
def reload_kb_endpoint():
    """Force reload of the Knowledge Base (used by Admin Dashboard after KB edits)."""
    global nlu
    try:
        if nlu is None:
            raise HTTPException(status_code=500, detail="NLU not initialized.")
        nlu.reload_kb()
        return {"status": "ok", "message": "Knowledge Base reloaded successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to reload KB: {e}")

# ---------- Startup ----------
@app.on_event("startup")
def startup_event():
    global nlu
    nlu = NLU()

# ---------- Forgot Password Flow ----------
@app.post("/auth/request-password-reset")
def request_password_reset(payload: PasswordResetRequest):
    conn = get_conn()
    user = get_user_by_email(conn, payload.email)
    if not user:
        raise HTTPException(status_code=404, detail="Email not found.")
    token = create_reset_token(payload.email, expires_minutes=10)
    return {"reset_token": token, "message": "Reset token created (valid for 10 minutes)."}

@app.post("/auth/reset-password")
def reset_password(payload: PasswordResetConfirm):
    email = verify_reset_token(payload.token)
    if not email:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    if len(payload.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    conn = get_conn()
    user = get_user_by_email(conn, email)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    hashed = hash_password(payload.new_password)
    with conn:
        conn.execute("UPDATE users SET password_hash=? WHERE email=?", (hashed, email))
    return {"message": "Password reset successful. Please log in with your new password."}
