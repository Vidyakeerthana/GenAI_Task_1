"""End-to-end tests for IntraSocial OOP models, decorators, generators, E2EE, and REST API."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from intrasocial.api.server import create_app
from intrasocial.crypto import (
    create_access_token,
    decrypt_direct_message,
    encrypt_direct_message,
    generate_user_keypair,
    unlock_private_key,
)
from intrasocial.models import Comment, Message, Post, User
from intrasocial.security import require_auth, require_role
from intrasocial.services.feed import stream_feed_posts


def test_oop_models_validation_and_serialization() -> None:
    user = User(id=1, username="Alice.Smith", display_name="Alice Smith", department="Engineering")
    assert user.username == "alice.smith"
    assert user.to_dict()["department"] == "Engineering"

    with pytest.raises(ValueError):
        User(id=2, username="a", display_name="Bad Username")

    post = Post(id=10, author_id=1, title="Hello LAN", content="Welcome to IntraSocial")
    assert post.to_dict()["title"] == "Hello LAN"

    comment = Comment(id=5, post_id=10, author_id=1, content="Great update")
    assert comment.to_dict()["post_id"] == 10

    with pytest.raises(ValueError):
        Message(
            id=1,
            sender_id=1,
            recipient_id=1,
            ciphertext="abc",
            nonce="xyz",
            sender_public_key="pk1",
            recipient_public_key="pk1",
        )


def test_decorators_enforce_auth_and_roles() -> None:
    @require_auth
    def protected_fn(token: str | None = None, current_user=None) -> str:
        return current_user["username"]

    @require_role("admin")
    def admin_only_fn(token: str | None = None, current_user=None) -> str:
        return "ok"

    with pytest.raises(PermissionError):
        protected_fn()

    member_token = create_access_token(1, "bob", "member")
    assert protected_fn(token=member_token) == "bob"

    with pytest.raises(PermissionError):
        admin_only_fn(token=member_token)

    admin_token = create_access_token(2, "alice", "admin")
    assert admin_only_fn(token=admin_token) == "ok"


def test_e2ee_keypair_and_message_roundtrip() -> None:
    alice_keys = generate_user_keypair("alice-pass-123")
    bob_keys = generate_user_keypair("bob-pass-456")

    alice_priv = unlock_private_key(
        "alice-pass-123",
        alice_keys["encrypted_private_key"],
        alice_keys["key_salt"],
        alice_keys["key_nonce"],
    )
    bob_priv = unlock_private_key(
        "bob-pass-456",
        bob_keys["encrypted_private_key"],
        bob_keys["key_salt"],
        bob_keys["key_nonce"],
    )

    secret_text = "Confidential LAN deployment key: 9941-ALPHA"
    ciphertext, nonce = encrypt_direct_message(alice_priv, bob_keys["public_key"], secret_text)
    assert secret_text not in ciphertext

    decrypted_by_bob = decrypt_direct_message(bob_priv, alice_keys["public_key"], ciphertext, nonce)
    decrypted_by_alice = decrypt_direct_message(alice_priv, bob_keys["public_key"], ciphertext, nonce)
    assert decrypted_by_bob == secret_text
    assert decrypted_by_alice == secret_text


def test_rest_api_end_to_end_and_generator_feed(tmp_path: Path) -> None:
    db_file = tmp_path / "test_intrasocial.db"
    app = create_app(db_path=db_file)
    client = TestClient(app)

    # Register two users
    reg_a = client.post(
        "/api/auth/register",
        json={
            "username": "alice",
            "password": "password123",
            "display_name": "Alice Admin",
            "department": "Platform",
        },
    )
    assert reg_a.status_code == 201
    data_a = reg_a.json()
    assert data_a["user"]["role"] == "admin"
    headers_a = {"Authorization": f"Bearer {data_a['access_token']}"}

    reg_b = client.post(
        "/api/auth/register",
        json={
            "username": "bob",
            "password": "password456",
            "display_name": "Bob Member",
            "department": "Security",
        },
    )
    assert reg_b.status_code == 201
    data_b = reg_b.json()
    assert data_b["user"]["role"] == "member"
    headers_b = {"Authorization": f"Bearer {data_b['access_token']}"}

    # Create 7 posts to verify generator batching
    for idx in range(7):
        res = client.post(
            "/api/posts",
            headers=headers_a,
            json={"title": f"Post {idx}", "content": f"Body {idx}", "category": "Engineering"},
        )
        assert res.status_code == 201

    # Generator yields batches of 3, 3, 1
    batches = list(stream_feed_posts(viewer_id=data_b["user"]["id"], batch_size=3, db_path=db_file))
    assert [len(b) for b in batches] == [3, 3, 1]

    # REST paginated feed
    page1 = client.get("/api/posts?limit=5&offset=0", headers=headers_b).json()
    assert len(page1["posts"]) == 5
    assert page1["has_more"] is True

    page2 = client.get(f"/api/posts?limit=5&offset={page1['next_offset']}", headers=headers_b).json()
    assert len(page2["posts"]) == 2
    assert page2["has_more"] is False

    # Like & Comment
    first_post_id = page1["posts"][0]["id"]
    like_res = client.post(f"/api/posts/{first_post_id}/like", headers=headers_b)
    assert like_res.status_code == 200
    assert like_res.json()["likes"] == 1

    cmt_res = client.post(
        f"/api/posts/{first_post_id}/comments",
        headers=headers_b,
        json={"content": "Looks good!"},
    )
    assert cmt_res.status_code == 201

    # E2EE Direct Message through API
    alice_priv = unlock_private_key(
        "password123",
        data_a["key_bundle"]["encrypted_private_key"],
        data_a["key_bundle"]["key_salt"],
        data_a["key_bundle"]["key_nonce"],
    )
    bob_priv = unlock_private_key(
        "password456",
        data_b["key_bundle"]["encrypted_private_key"],
        data_b["key_bundle"]["key_salt"],
        data_b["key_bundle"]["key_nonce"],
    )
    ct, nonce = encrypt_direct_message(alice_priv, data_b["user"]["public_key"], "Meet in Room 4B")
    msg_res = client.post(
        "/api/messages",
        headers=headers_a,
        json={"recipient_id": data_b["user"]["id"], "ciphertext": ct, "nonce": nonce},
    )
    assert msg_res.status_code == 201
    assert "Meet in Room 4B" not in msg_res.text

    convo = client.get(f"/api/messages/{data_a['user']['id']}", headers=headers_b).json()["messages"]
    assert len(convo) == 1
    assert (
        decrypt_direct_message(
            bob_priv,
            data_a["user"]["public_key"],
            convo[0]["ciphertext"],
            convo[0]["nonce"],
        )
        == "Meet in Room 4B"
    )

    # Webhook integration
    hook_res = client.post(
        "/api/integrations/webhook",
        headers=headers_a,
        json={"integration_name": "BuildBot", "title": "Release v1.0", "content": "Deployed to LAN"},
    )
    assert hook_res.status_code == 201
