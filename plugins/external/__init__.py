"""External-API integration plugin — async proxy + aggregate JSONPlaceholder.

Pattern: an outbound adapter (HttpClient) injected via DI. Handlers depend on a
client, not on httpx directly. Async, so the event loop can hold many concurrent
upstream calls without pinning one worker per request, and so the two calls in
user_summary can run at the same time.

Upstream: https://jsonplaceholder.typicode.com
"""

import asyncio
import functools
import json

import httpx
from robyn import SubRouter

from core.web import json_response

PLUGIN_NAME = "external"

router = SubRouter(__file__, prefix="/external")


class UpstreamError(Exception):
    """The upstream API failed: network, timeout, or non-2xx."""

    def __init__(self, status, message):
        self.status = status  # status to return to our caller
        super().__init__(message)


class HttpClient:
    """Async JSON-over-HTTP client: the outbound adapter for one external API."""

    def __init__(self, base_url, timeout=5.0):
        self._client = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=timeout)

    async def get(self, path):
        # only build paths from validated input (handlers int() the ids).
        try:
            resp = await self._client.get(path)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            code = e.response.status_code
            raise UpstreamError(code, f"upstream {code} for {path}") from e
        except httpx.HTTPError as e:
            raise UpstreamError(502, f"upstream unreachable: {e}") from e


def upstream_safe(handler):
    """Map UpstreamError raised in an async handler to an (error, status) response.

    Robyn resolves params via inspect.signature (follows __wrapped__) and detects
    async via iscoroutinefunction; the wrapper is `async def`, so both keep working.
    """

    @functools.wraps(handler)
    async def wrapper(*args, **kwargs):
        try:
            return await handler(*args, **kwargs)
        except UpstreamError as e:
            return json_response({"error": str(e)}, e.status)

    return wrapper


@router.get("/posts")
@upstream_safe
async def list_posts(query_params, global_dependencies):
    try:
        limit = int(query_params.get("limit", "10"))
    except (TypeError, ValueError):
        limit = 10
    limit = max(1, min(limit, 100))  # clamp untrusted input
    posts = await global_dependencies["jsonplaceholder"].get("/posts")
    return {"count": len(posts), "posts": posts[:limit]}


@router.get("/posts/:id")
@upstream_safe
async def get_post(path_params, global_dependencies):
    pid = int(path_params["id"])
    return await global_dependencies["jsonplaceholder"].get(f"/posts/{pid}")


@router.get("/users/:id/summary")
@upstream_safe
async def user_summary(path_params, global_dependencies):
    """Aggregate two upstream calls, run concurrently via asyncio.gather."""
    client = global_dependencies["jsonplaceholder"]
    uid = int(path_params["id"])
    user, posts = await asyncio.gather(
        client.get(f"/users/{uid}"),
        client.get(f"/users/{uid}/posts"),
    )
    return {
        "id": uid,
        "name": user.get("name"),
        "email": user.get("email"),
        "post_count": len(posts),
    }


def register(app):
    # base_url hardcoded; read it from config/env for staging vs prod.
    app.inject_global(
        jsonplaceholder=HttpClient("https://jsonplaceholder.typicode.com")
    )
    app.include_router(router)


if __name__ == "__main__":
    # self-check: fake async client, assert aggregation + error mapping.
    class FakeClient:
        async def get(self, path):
            return {
                "/users/1": {"name": "Ada", "email": "ada@x.com"},
                "/users/1/posts": [{"id": 1}, {"id": 2}, {"id": 3}],
            }[path]

    class Boom:
        async def get(self, path):
            raise UpstreamError(502, "down")

    out = asyncio.run(user_summary({"id": "1"}, {"jsonplaceholder": FakeClient()}))
    assert out == {"id": 1, "name": "Ada", "email": "ada@x.com", "post_count": 3}, out
    err = asyncio.run(get_post({"id": "5"}, {"jsonplaceholder": Boom()}))
    assert err.status_code == 502, err.status_code
    assert json.loads(err.description) == {"error": "down"}, err.description
    print("external async self-check OK")
