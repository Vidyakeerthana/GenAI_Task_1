"""FastAPI REST API server for IntraSocial."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from intrasocial import config
from intrasocial.crypto import (
    create_access_token,
    generate_user_keypair,
    hash_password,
    verify_password,
)
from intrasocial.database import get_connection, init_db
from intrasocial.models import Comment, Message, Post, User, utc_now_iso
from intrasocial.security import require_auth, require_role
from intrasocial.services.feed import load_feed_slice


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=6, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=80)
    department: str = Field(default="General", max_length=60)
    bio: str = Field(default="", max_length=300)


class LoginRequest(BaseModel):
    username: str
    password: str


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    department: str | None = Field(default=None, max_length=60)
    bio: str | None = Field(default=None, max_length=300)


class PostCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=140)
    content: str = Field(..., min_length=1, max_length=5000)
    category: str = Field(default="Announcement", max_length=40)


class CommentCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=1500)


class MessageSendRequest(BaseModel):
    recipient_id: int
    ciphertext: str
    nonce: str


class IntegrationCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    source_type: str = Field(default="webhook", max_length=40)
    endpoint_url: str = Field(default="", max_length=300)


class WebhookIngestRequest(BaseModel):
    integration_name: str = Field(..., min_length=1, max_length=80)
    title: str = Field(..., min_length=1, max_length=140)
    content: str = Field(..., min_length=1, max_length=5000)


# ---------------------------------------------------------------------------
# App Factory
# ---------------------------------------------------------------------------

def create_app(db_path: Path | None = None) -> FastAPI:
    """Create and configure the IntraSocial FastAPI application."""
    target_db = Path(db_path) if db_path else config.DB_PATH

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db(target_db)
        yield

    app = FastAPI(
        title="IntraSocial REST API",
        version="1.0.0",
        description="LAN-based internal social media platform with E2EE direct messaging.",
        lifespan=lifespan,
    )

    # Ensure DB is initialized even if lifespan isn't triggered in certain test harnesses
    init_db(target_db)

    @app.get("/api/health")
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "intrasocial-api"}

    # -----------------------------------------------------------------------
    # Authentication
    # -----------------------------------------------------------------------

    @app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
    async def register(payload: RegisterRequest) -> dict[str, Any]:
        try:
            user_model = User(
                id=None,
                username=payload.username,
                display_name=payload.display_name,
                department=payload.department,
                role="member",
                bio=payload.bio,
            )
            pw_hash, pw_salt = hash_password(payload.password)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        key_bundle = generate_user_keypair(payload.password)

        with get_connection(target_db) as conn:
            existing = conn.execute(
                "SELECT id FROM users WHERE username = ?",
                (user_model.username,),
            ).fetchone()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Username is already registered.",
                )

            # First user on the LAN instance becomes admin automatically
            total_users = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
            assigned_role = "admin" if total_users == 0 else "member"

            cursor = conn.execute(
                """
                INSERT INTO users (
                    username, display_name, department, role, bio,
                    password_hash, password_salt,
                    public_key, encrypted_private_key, key_salt, key_nonce, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_model.username,
                    user_model.display_name,
                    user_model.department,
                    assigned_role,
                    user_model.bio,
                    pw_hash,
                    pw_salt,
                    key_bundle["public_key"],
                    key_bundle["encrypted_private_key"],
                    key_bundle["key_salt"],
                    key_bundle["key_nonce"],
                    user_model.created_at,
                ),
            )
            conn.commit()
            user_id = int(cursor.lastrowid)
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

        created_user = User.from_row(row)
        token = create_access_token(created_user.id, created_user.username, created_user.role)
        return {
            "access_token": token,
            "user": created_user.to_dict(),
            "key_bundle": key_bundle,
        }

    @app.post("/api/auth/login")
    async def login(payload: LoginRequest) -> dict[str, Any]:
        username = payload.username.strip().lower()
        with get_connection(target_db) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username,),
            ).fetchone()

        if not row or not verify_password(payload.password, row["password_hash"], row["password_salt"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password.",
            )

        user = User.from_row(row)
        token = create_access_token(user.id, user.username, user.role)
        return {
            "access_token": token,
            "user": user.to_dict(),
            "key_bundle": {
                "public_key": row["public_key"],
                "encrypted_private_key": row["encrypted_private_key"],
                "key_salt": row["key_salt"],
                "key_nonce": row["key_nonce"],
            },
        }

    # -----------------------------------------------------------------------
    # Users & Profiles
    # -----------------------------------------------------------------------

    @app.get("/api/users")
    @require_auth
    async def list_users(request: Request) -> dict[str, Any]:
        with get_connection(target_db) as conn:
            rows = conn.execute(
                "SELECT * FROM users ORDER BY display_name ASC"
            ).fetchall()
        return {"users": [User.from_row(r).to_dict() for r in rows]}

    @app.get("/api/users/me")
    @require_auth
    async def get_my_profile(request: Request) -> dict[str, Any]:
        current_user = request.state.current_user
        with get_connection(target_db) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (current_user["sub"],),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        return {"user": User.from_row(row).to_dict()}

    @app.put("/api/users/me")
    @require_auth
    async def update_my_profile(
        request: Request,
        payload: ProfileUpdateRequest,
    ) -> dict[str, Any]:
        current_user = request.state.current_user
        with get_connection(target_db) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (current_user["sub"],),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

            new_display = payload.display_name.strip() if payload.display_name is not None else row["display_name"]
            new_dept = (payload.department.strip() or "General") if payload.department is not None else row["department"]
            new_bio = payload.bio.strip() if payload.bio is not None else row["bio"]

            if not new_display:
                raise HTTPException(status_code=400, detail="Display name cannot be empty.")

            conn.execute(
                "UPDATE users SET display_name = ?, department = ?, bio = ? WHERE id = ?",
                (new_display, new_dept, new_bio, current_user["sub"]),
            )
            conn.commit()
            updated = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (current_user["sub"],),
            ).fetchone()
        return {"user": User.from_row(updated).to_dict()}

    # -----------------------------------------------------------------------
    # Posts & Comments (Generator-backed feed)
    # -----------------------------------------------------------------------

    @app.get("/api/posts")
    @require_auth
    async def get_feed(
        request: Request,
        limit: int = Query(default=5, ge=1, le=50),
        offset: int = Query(default=0, ge=0),
        category: str | None = Query(default=None),
        q: str | None = Query(default=None),
    ) -> dict[str, Any]:
        current_user = request.state.current_user
        posts, has_more = load_feed_slice(
            viewer_id=int(current_user["sub"]),
            limit=limit,
            offset=offset,
            category=category,
            search_query=q,
            db_path=target_db,
        )
        return {
            "posts": [p.to_dict() for p in posts],
            "has_more": has_more,
            "next_offset": offset + len(posts),
        }

    @app.post("/api/posts", status_code=status.HTTP_201_CREATED)
    @require_auth
    async def create_post(
        request: Request,
        payload: PostCreateRequest,
    ) -> dict[str, Any]:
        current_user = request.state.current_user
        try:
            post = Post(
                id=None,
                author_id=int(current_user["sub"]),
                title=payload.title,
                content=payload.content,
                category=payload.category,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        with get_connection(target_db) as conn:
            cursor = conn.execute(
                """
                INSERT INTO posts (author_id, title, content, category, likes, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (post.author_id, post.title, post.content, post.category, post.created_at),
            )
            conn.commit()
            post_id = int(cursor.lastrowid)
            row = conn.execute(
                """
                SELECT p.*, u.username AS author_username,
                       u.display_name AS author_display_name,
                       u.department AS author_department,
                       0 AS comment_count, 0 AS liked_by_me
                FROM posts p JOIN users u ON u.id = p.author_id
                WHERE p.id = ?
                """,
                (post_id,),
            ).fetchone()
        return {"post": Post.from_row(row).to_dict()}

    @app.delete("/api/posts/{post_id}")
    @require_auth
    async def delete_post(
        request: Request,
        post_id: int,
    ) -> dict[str, str]:
        current_user = request.state.current_user
        with get_connection(target_db) as conn:
            row = conn.execute("SELECT author_id FROM posts WHERE id = ?", (post_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Post not found.")
            if row["author_id"] != current_user["sub"] and current_user.get("role") != "admin":
                raise HTTPException(status_code=403, detail="Not authorized to delete this post.")
            conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
            conn.commit()
        return {"status": "deleted"}

    @app.post("/api/posts/{post_id}/like")
    @require_auth
    async def toggle_like(
        request: Request,
        post_id: int,
    ) -> dict[str, Any]:
        user_id = int(request.state.current_user["sub"])
        with get_connection(target_db) as conn:
            post_row = conn.execute("SELECT id FROM posts WHERE id = ?", (post_id,)).fetchone()
            if not post_row:
                raise HTTPException(status_code=404, detail="Post not found.")

            liked = conn.execute(
                "SELECT 1 FROM post_likes WHERE post_id = ? AND user_id = ?",
                (post_id, user_id),
            ).fetchone()

            if liked:
                conn.execute(
                    "DELETE FROM post_likes WHERE post_id = ? AND user_id = ?",
                    (post_id, user_id),
                )
                conn.execute("UPDATE posts SET likes = MAX(0, likes - 1) WHERE id = ?", (post_id,))
                is_liked = False
            else:
                conn.execute(
                    "INSERT INTO post_likes (post_id, user_id, created_at) VALUES (?, ?, ?)",
                    (post_id, user_id, utc_now_iso()),
                )
                conn.execute("UPDATE posts SET likes = likes + 1 WHERE id = ?", (post_id,))
                is_liked = True

            conn.commit()
            likes_count = conn.execute("SELECT likes FROM posts WHERE id = ?", (post_id,)).fetchone()["likes"]
        return {"post_id": post_id, "likes": likes_count, "liked_by_me": is_liked}

    @app.get("/api/posts/{post_id}/comments")
    @require_auth
    async def get_comments(
        request: Request,
        post_id: int,
    ) -> dict[str, Any]:
        with get_connection(target_db) as conn:
            rows = conn.execute(
                """
                SELECT c.*, u.username AS author_username, u.display_name AS author_display_name
                FROM comments c
                JOIN users u ON u.id = c.author_id
                WHERE c.post_id = ?
                ORDER BY c.created_at ASC, c.id ASC
                """,
                (post_id,),
            ).fetchall()
        return {"comments": [Comment.from_row(r).to_dict() for r in rows]}

    @app.post("/api/posts/{post_id}/comments", status_code=status.HTTP_201_CREATED)
    @require_auth
    async def add_comment(
        request: Request,
        post_id: int,
        payload: CommentCreateRequest,
    ) -> dict[str, Any]:
        current_user = request.state.current_user
        try:
            comment = Comment(
                id=None,
                post_id=post_id,
                author_id=int(current_user["sub"]),
                content=payload.content,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        with get_connection(target_db) as conn:
            exists = conn.execute("SELECT id FROM posts WHERE id = ?", (post_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Post not found.")
            cursor = conn.execute(
                "INSERT INTO comments (post_id, author_id, content, created_at) VALUES (?, ?, ?, ?)",
                (comment.post_id, comment.author_id, comment.content, comment.created_at),
            )
            conn.commit()
            cid = int(cursor.lastrowid)
            row = conn.execute(
                """
                SELECT c.*, u.username AS author_username, u.display_name AS author_display_name
                FROM comments c JOIN users u ON u.id = c.author_id
                WHERE c.id = ?
                """,
                (cid,),
            ).fetchone()
        return {"comment": Comment.from_row(row).to_dict()}

    # -----------------------------------------------------------------------
    # End-to-End Encrypted Direct Messages
    # -----------------------------------------------------------------------

    @app.post("/api/messages", status_code=status.HTTP_201_CREATED)
    @require_auth
    async def send_encrypted_message(
        request: Request,
        payload: MessageSendRequest,
    ) -> dict[str, Any]:
        sender_id = int(request.state.current_user["sub"])
        with get_connection(target_db) as conn:
            sender = conn.execute(
                "SELECT id, username, public_key FROM users WHERE id = ?",
                (sender_id,),
            ).fetchone()
            recipient = conn.execute(
                "SELECT id, username, public_key FROM users WHERE id = ?",
                (payload.recipient_id,),
            ).fetchone()
            if not recipient:
                raise HTTPException(status_code=404, detail="Recipient user not found.")

            try:
                msg = Message(
                    id=None,
                    sender_id=sender_id,
                    recipient_id=payload.recipient_id,
                    ciphertext=payload.ciphertext,
                    nonce=payload.nonce,
                    sender_public_key=sender["public_key"],
                    recipient_public_key=recipient["public_key"],
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            cursor = conn.execute(
                """
                INSERT INTO messages (
                    sender_id, recipient_id, ciphertext, nonce,
                    sender_public_key, recipient_public_key, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.sender_id,
                    msg.recipient_id,
                    msg.ciphertext,
                    msg.nonce,
                    msg.sender_public_key,
                    msg.recipient_public_key,
                    msg.created_at,
                ),
            )
            conn.commit()
            msg_id = int(cursor.lastrowid)
            row = conn.execute(
                """
                SELECT m.*, s.username AS sender_username, r.username AS recipient_username
                FROM messages m
                JOIN users s ON s.id = m.sender_id
                JOIN users r ON r.id = m.recipient_id
                WHERE m.id = ?
                """,
                (msg_id,),
            ).fetchone()
        return {"message": Message.from_row(row).to_dict()}

    @app.get("/api/messages/{peer_id}")
    @require_auth
    async def get_conversation(
        request: Request,
        peer_id: int,
    ) -> dict[str, Any]:
        me_id = int(request.state.current_user["sub"])
        with get_connection(target_db) as conn:
            rows = conn.execute(
                """
                SELECT m.*, s.username AS sender_username, r.username AS recipient_username
                FROM messages m
                JOIN users s ON s.id = m.sender_id
                JOIN users r ON r.id = m.recipient_id
                WHERE (m.sender_id = ? AND m.recipient_id = ?)
                   OR (m.sender_id = ? AND m.recipient_id = ?)
                ORDER BY m.created_at ASC, m.id ASC
                """,
                (me_id, peer_id, peer_id, me_id),
            ).fetchall()
        return {"messages": [Message.from_row(r).to_dict() for r in rows]}

    # -----------------------------------------------------------------------
    # External Integrations & Webhooks
    # -----------------------------------------------------------------------

    @app.get("/api/integrations")
    @require_auth
    async def list_integrations(request: Request) -> dict[str, Any]:
        with get_connection(target_db) as conn:
            rows = conn.execute("SELECT * FROM integrations ORDER BY id DESC").fetchall()
        return {"integrations": [dict(r) for r in rows]}

    @app.post("/api/integrations", status_code=status.HTTP_201_CREATED)
    @require_role("admin", "member")
    async def register_integration(
        request: Request,
        payload: IntegrationCreateRequest,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with get_connection(target_db) as conn:
            cursor = conn.execute(
                """
                INSERT INTO integrations (name, source_type, endpoint_url, status, last_payload, updated_at)
                VALUES (?, ?, ?, 'active', '', ?)
                """,
                (payload.name.strip(), payload.source_type.strip(), payload.endpoint_url.strip(), now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM integrations WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return {"integration": dict(row)}

    @app.post("/api/integrations/webhook", status_code=status.HTTP_201_CREATED)
    @require_auth
    async def ingest_webhook_event(
        request: Request,
        payload: WebhookIngestRequest,
    ) -> dict[str, Any]:
        """Ingest an external integration event and publish it as an internal feed post."""
        current_user = request.state.current_user
        now = utc_now_iso()
        with get_connection(target_db) as conn:
            conn.execute(
                """
                UPDATE integrations
                SET last_payload = ?, updated_at = ?
                WHERE name = ?
                """,
                (payload.title, now, payload.integration_name),
            )
            cursor = conn.execute(
                """
                INSERT INTO posts (author_id, title, content, category, likes, created_at)
                VALUES (?, ?, ?, 'Integration', 0, ?)
                """,
                (
                    int(current_user["sub"]),
                    f"[{payload.integration_name}] {payload.title}",
                    payload.content,
                    now,
                ),
            )
            conn.commit()
            post_id = int(cursor.lastrowid)
        return {"status": "ingested", "post_id": post_id}

    return app


app = create_app()
