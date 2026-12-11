"""Authentication and role-based access control decorators."""

from __future__ import annotations

from functools import wraps
import inspect
from typing import Any, Callable

from fastapi import HTTPException, Request, status

from intrasocial.crypto import verify_access_token


def _extract_bearer_token(kwargs: dict[str, Any]) -> str | None:
    """Extract bearer token from a FastAPI Request or explicit `token` kwarg."""
    if "token" in kwargs and isinstance(kwargs["token"], str):
        return kwargs["token"]
    request = kwargs.get("request")
    if isinstance(request, Request):
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            return auth_header[7:].strip()
    return None


def _authenticate(kwargs: dict[str, Any], is_http: bool) -> dict[str, Any]:
    """Verify credentials from kwargs/request and return token claims."""
    request = kwargs.get("request")
    claims = kwargs.get("current_user")
    if claims is None:
        token = _extract_bearer_token(kwargs)
        if not token:
            if is_http:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication credentials were not provided.",
                )
            raise PermissionError("Authentication credentials were not provided.")
        try:
            claims = verify_access_token(token)
        except ValueError as exc:
            if is_http:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=str(exc),
                ) from exc
            raise PermissionError(str(exc)) from exc
    if isinstance(request, Request):
        request.state.current_user = claims
    return claims


def require_auth(func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator enforcing valid bearer token authentication on sync or async callables."""
    sig_params = inspect.signature(func).parameters

    if inspect.iscoroutinefunction(func):

        @wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            claims = _authenticate(kwargs, is_http=True)
            if "current_user" in sig_params:
                kwargs["current_user"] = claims
            return await func(*args, **kwargs)

        return async_wrapper

    @wraps(func)
    def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
        claims = _authenticate(kwargs, is_http=False)
        if "current_user" in sig_params:
            kwargs["current_user"] = claims
        return func(*args, **kwargs)

    return sync_wrapper


def require_role(*allowed_roles: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator enforcing that the authenticated user has one of `allowed_roles`."""
    normalized = {r.lower() for r in allowed_roles}

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        sig_params = inspect.signature(func).parameters

        if inspect.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                claims = _authenticate(kwargs, is_http=True)
                role = str(claims.get("role", "")).lower()
                if role not in normalized:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Access denied. Required role: {', '.join(sorted(normalized))}.",
                    )
                if "current_user" in sig_params:
                    kwargs["current_user"] = claims
                return await func(*args, **kwargs)

            return async_wrapper

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            claims = _authenticate(kwargs, is_http=False)
            role = str(claims.get("role", "")).lower()
            if role not in normalized:
                raise PermissionError(
                    f"Access denied. Required role: {', '.join(sorted(normalized))}."
                )
            if "current_user" in sig_params:
                kwargs["current_user"] = claims
            return func(*args, **kwargs)

        return sync_wrapper

    return decorator
