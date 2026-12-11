"""Async I/O REST API client using httpx and asyncio.gather for concurrent requests."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from intrasocial import config


class AsyncIntraSocialClient:
    """Concurrent HTTP client for communicating with the IntraSocial REST API."""

    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self.base_url = (base_url or config.API_BASE_URL).rstrip("/")
        self.token = token

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    async def _request(
        self,
        client: httpx.AsyncClient,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = await client.request(
            method=method,
            url=f"{self.base_url}{path}",
            headers=self._headers(),
            json=json_body,
            params=params,
            timeout=15.0,
        )
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except Exception:
                detail = response.text
            raise RuntimeError(f"API error ({response.status_code}): {detail}")
        return response.json()

    async def register(
        self,
        username: str,
        password: str,
        display_name: str,
        department: str,
        bio: str = "",
    ) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "POST",
                "/api/auth/register",
                json_body={
                    "username": username,
                    "password": password,
                    "display_name": display_name,
                    "department": department,
                    "bio": bio,
                },
            )

    async def login(self, username: str, password: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "POST",
                "/api/auth/login",
                json_body={"username": username, "password": password},
            )

    async def fetch_workspace_snapshot(
        self,
        feed_limit: int = 5,
        feed_offset: int = 0,
        category: str | None = None,
        search_query: str | None = None,
    ) -> dict[str, Any]:
        """
        Concurrently fetch profile, feed posts, user directory, and integrations
        using asyncio.gather over a shared AsyncClient connection pool.
        """
        params: dict[str, Any] = {"limit": feed_limit, "offset": feed_offset}
        if category and category != "All":
            params["category"] = category
        if search_query:
            params["q"] = search_query

        async with httpx.AsyncClient() as client:
            me_res, feed_res, users_res, integrations_res = await asyncio.gather(
                self._request(client, "GET", "/api/users/me"),
                self._request(client, "GET", "/api/posts", params=params),
                self._request(client, "GET", "/api/users"),
                self._request(client, "GET", "/api/integrations"),
            )
        return {
            "me": me_res["user"],
            "posts": feed_res["posts"],
            "has_more": feed_res["has_more"],
            "next_offset": feed_res["next_offset"],
            "users": users_res["users"],
            "integrations": integrations_res["integrations"],
        }

    async def fetch_feed(
        self,
        limit: int = 5,
        offset: int = 0,
        category: str | None = None,
        search_query: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if category and category != "All":
            params["category"] = category
        if search_query:
            params["q"] = search_query
        async with httpx.AsyncClient() as client:
            return await self._request(client, "GET", "/api/posts", params=params)

    async def create_post(self, title: str, content: str, category: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "POST",
                "/api/posts",
                json_body={"title": title, "content": content, "category": category},
            )

    async def delete_post(self, post_id: int) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(client, "DELETE", f"/api/posts/{post_id}")

    async def toggle_like(self, post_id: int) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(client, "POST", f"/api/posts/{post_id}/like")

    async def fetch_comments(self, post_id: int) -> list[dict[str, Any]]:
        async with httpx.AsyncClient() as client:
            res = await self._request(client, "GET", f"/api/posts/{post_id}/comments")
            return res["comments"]

    async def add_comment(self, post_id: int, content: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "POST",
                f"/api/posts/{post_id}/comments",
                json_body={"content": content},
            )

    async def update_profile(self, display_name: str, department: str, bio: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "PUT",
                "/api/users/me",
                json_body={"display_name": display_name, "department": department, "bio": bio},
            )

    async def send_encrypted_message(self, recipient_id: int, ciphertext: str, nonce: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "POST",
                "/api/messages",
                json_body={"recipient_id": recipient_id, "ciphertext": ciphertext, "nonce": nonce},
            )

    async def fetch_conversation(self, peer_id: int) -> list[dict[str, Any]]:
        async with httpx.AsyncClient() as client:
            res = await self._request(client, "GET", f"/api/messages/{peer_id}")
            return res["messages"]

    async def register_integration(self, name: str, source_type: str, endpoint_url: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "POST",
                "/api/integrations",
                json_body={"name": name, "source_type": source_type, "endpoint_url": endpoint_url},
            )

    async def trigger_webhook(self, integration_name: str, title: str, content: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            return await self._request(
                client,
                "POST",
                "/api/integrations/webhook",
                json_body={"integration_name": integration_name, "title": title, "content": content},
            )


def run_async(coro: Any) -> Any:
    """Execute an async coroutine safely from synchronous Streamlit callbacks."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)
