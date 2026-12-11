"""Object-Oriented domain models for IntraSocial."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from typing import Any, Mapping


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
VALID_ROLES = {"member", "admin"}


@dataclass
class User:
    """Represents an internal network user with E2EE public key metadata."""

    id: int | None
    username: str
    display_name: str
    department: str = "General"
    role: str = "member"
    bio: str = ""
    public_key: str = ""
    created_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        self.username = self.username.strip().lower()
        self.display_name = self.display_name.strip()
        self.department = self.department.strip() or "General"
        self.role = self.role.strip().lower() or "member"
        self.bio = self.bio.strip()

        if not USERNAME_RE.match(self.username):
            raise ValueError(
                "Username must be 3-32 characters and contain only letters, digits, '.', '_', or '-'."
            )
        if not self.display_name:
            raise ValueError("Display name cannot be empty.")
        if self.role not in VALID_ROLES:
            raise ValueError(f"Role must be one of {sorted(VALID_ROLES)}.")

    def is_admin(self) -> bool:
        """Return True if the user holds the admin role."""
        return self.role == "admin"

    def to_dict(self) -> dict[str, Any]:
        """Serialize public user profile fields."""
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "department": self.department,
            "role": self.role,
            "bio": self.bio,
            "public_key": self.public_key,
            "created_at": self.created_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> User:
        """Construct a User instance from a database row."""
        return cls(
            id=row["id"],
            username=row["username"],
            display_name=row["display_name"],
            department=row["department"],
            role=row["role"],
            bio=row["bio"],
            public_key=row["public_key"],
            created_at=row["created_at"],
        )


@dataclass
class Post:
    """Represents an internal feed post."""

    id: int | None
    author_id: int
    title: str
    content: str
    category: str = "Announcement"
    likes: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    author_username: str = ""
    author_display_name: str = ""
    author_department: str = ""
    comment_count: int = 0
    liked_by_me: bool = False

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        self.content = self.content.strip()
        self.category = self.category.strip() or "Announcement"
        if not self.title or len(self.title) > 140:
            raise ValueError("Post title must be between 1 and 140 characters.")
        if not self.content or len(self.content) > 5000:
            raise ValueError("Post content must be between 1 and 5000 characters.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize post for API responses."""
        return {
            "id": self.id,
            "author_id": self.author_id,
            "author_username": self.author_username,
            "author_display_name": self.author_display_name,
            "author_department": self.author_department,
            "title": self.title,
            "content": self.content,
            "category": self.category,
            "likes": self.likes,
            "comment_count": self.comment_count,
            "liked_by_me": self.liked_by_me,
            "created_at": self.created_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Post:
        """Construct a Post instance from a database row."""
        keys = row.keys() if hasattr(row, "keys") else ()
        return cls(
            id=row["id"],
            author_id=row["author_id"],
            title=row["title"],
            content=row["content"],
            category=row["category"],
            likes=row["likes"],
            created_at=row["created_at"],
            author_username=row["author_username"] if "author_username" in keys else "",
            author_display_name=row["author_display_name"] if "author_display_name" in keys else "",
            author_department=row["author_department"] if "author_department" in keys else "",
            comment_count=row["comment_count"] if "comment_count" in keys else 0,
            liked_by_me=bool(row["liked_by_me"]) if "liked_by_me" in keys else False,
        )


@dataclass
class Comment:
    """Represents a comment attached to a Post."""

    id: int | None
    post_id: int
    author_id: int
    content: str
    created_at: str = field(default_factory=utc_now_iso)
    author_username: str = ""
    author_display_name: str = ""

    def __post_init__(self) -> None:
        self.content = self.content.strip()
        if not self.content or len(self.content) > 1500:
            raise ValueError("Comment must be between 1 and 1500 characters.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize comment for API responses."""
        return {
            "id": self.id,
            "post_id": self.post_id,
            "author_id": self.author_id,
            "author_username": self.author_username,
            "author_display_name": self.author_display_name,
            "content": self.content,
            "created_at": self.created_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Comment:
        """Construct a Comment instance from a database row."""
        keys = row.keys() if hasattr(row, "keys") else ()
        return cls(
            id=row["id"],
            post_id=row["post_id"],
            author_id=row["author_id"],
            content=row["content"],
            created_at=row["created_at"],
            author_username=row["author_username"] if "author_username" in keys else "",
            author_display_name=row["author_display_name"] if "author_display_name" in keys else "",
        )


@dataclass
class Message:
    """Represents an end-to-end encrypted direct message."""

    id: int | None
    sender_id: int
    recipient_id: int
    ciphertext: str
    nonce: str
    sender_public_key: str
    recipient_public_key: str
    created_at: str = field(default_factory=utc_now_iso)
    sender_username: str = ""
    recipient_username: str = ""

    def __post_init__(self) -> None:
        if self.sender_id == self.recipient_id:
            raise ValueError("Sender and recipient must be different users.")
        if not self.ciphertext or not self.nonce:
            raise ValueError("Encrypted message requires ciphertext and nonce.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize encrypted message envelope."""
        return {
            "id": self.id,
            "sender_id": self.sender_id,
            "recipient_id": self.recipient_id,
            "sender_username": self.sender_username,
            "recipient_username": self.recipient_username,
            "ciphertext": self.ciphertext,
            "nonce": self.nonce,
            "sender_public_key": self.sender_public_key,
            "recipient_public_key": self.recipient_public_key,
            "created_at": self.created_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Message:
        """Construct a Message instance from a database row."""
        keys = row.keys() if hasattr(row, "keys") else ()
        return cls(
            id=row["id"],
            sender_id=row["sender_id"],
            recipient_id=row["recipient_id"],
            ciphertext=row["ciphertext"],
            nonce=row["nonce"],
            sender_public_key=row["sender_public_key"],
            recipient_public_key=row["recipient_public_key"],
            created_at=row["created_at"],
            sender_username=row["sender_username"] if "sender_username" in keys else "",
            recipient_username=row["recipient_username"] if "recipient_username" in keys else "",
        )
