"""Mode-scoped stdio MCP bridge to the loopback AION runtime."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx
from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations

OWNER_MCP_MODE = "owner"
MCP_MODE_ENV = "AION_MCP_MODE"


def _error(message: str, metadata: dict[str, str] | None = None) -> CallToolResult:
    return CallToolResult(is_error=True, content=[TextContent(type="text", text=message)], meta=metadata)


async def runtime_status() -> CallToolResult:
    """Read AION runtime status through its owner policy. Accepts no commands or arguments."""
    token = (os.getenv("AION_OWNER_TOKEN") or "").strip()
    if not token:
        return _error("Policy denied: AION_OWNER_TOKEN is not configured.")
    metadata = None
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await client.get(
                "http://127.0.0.1:8000/owner/runtime/status",
                headers={"Authorization": f"Bearer {token}"},
            )
        request_id = response.headers.get("x-aion-request-id", "")
        if re.fullmatch(r"[0-9a-f]{32}", request_id):
            metadata = {"aion/request_id": request_id}
        if response.status_code in {401, 403, 503}:
            return _error("Policy denied: runtime owner authorization unavailable or rejected.", metadata)
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        if data.get("source") != "runtime_status" or data.get("ok") is not True:
            return _error("Runtime returned an invalid status response.", metadata)
    except (httpx.HTTPError, ValueError, AttributeError):
        return _error("AION runtime is disconnected or unavailable.", metadata)
    return CallToolResult(content=[TextContent(type="text", text=response.text)], structured_content=data, meta=metadata)


def create_mcp(mode: str | None = None) -> MCPServer:
    """Create the single read-only MCP surface."""
    selected = (mode or os.getenv(MCP_MODE_ENV, OWNER_MCP_MODE)).strip().lower()
    if selected != OWNER_MCP_MODE:
        raise ValueError(f"{MCP_MODE_ENV} only supports {OWNER_MCP_MODE!r}")
    server = MCPServer("AION runtime status")
    server.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        )
    )(runtime_status)
    return server


mcp = create_mcp()


if __name__ == "__main__":
    mcp.run(transport="stdio")
