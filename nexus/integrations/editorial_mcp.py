"""Optional, authenticated MCP interface for editorial intake and status."""
import hmac
import os

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from ..operations.media_factory.editorial import Production


class TokenBoundary:
    def __init__(self, app, token):
        self.app = app
        self.expected = ("Bearer " + token).encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            supplied = Headers(scope=scope).get("authorization", "").encode()
            if not hmac.compare_digest(supplied, self.expected):
                response = JSONResponse({"error": "authentication_required"}, status_code=401,
                                        headers={"WWW-Authenticate": "Bearer"})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_mcp(platform, token=None):
    from mcp.server.fastmcp import FastMCP

    token = token or os.getenv("NEXUS_MCP_ACCESS_TOKEN", "")
    if len(token) < 32 or not token.isascii() or any(char.isspace() for char in token):
        raise ValueError("NEXUS_MCP_ACCESS_TOKEN requires at least 32 ASCII characters without spaces")
    if not platform.editorial:
        raise ValueError("Media Factory editorial operation is required")
    mcp = FastMCP("NEXUS Editorial", host="127.0.0.1", stateless_http=True, json_response=True)

    @mcp.tool()
    def enqueue_production(channel: str, idempotency: str, topic: str = "") -> dict:
        """Queue one experimental short by existing profile. Publication is always simulated."""
        run_id = platform.editorial.enqueue(Production(channel=channel, topic=topic, idempotency=idempotency))
        return {"id": run_id}

    @mcp.tool()
    def production_status(run_id: str) -> dict:
        """Read state and step names of an experimental editorial run."""
        row = platform.store.detail(run_id)
        if row["workflow"] != "intelligent_short":
            raise ValueError("Editorial production not found")
        return {name: row[name] for name in ("id", "state", "cursor", "steps")}

    return TokenBoundary(mcp.streamable_http_app(), token)

