"""The MCP resource server at /api/mcp.

The REST API is the tool catalog: FastMCP builds one tool per route from FastAPI's OpenAPI schema
and calls the route in-process as the connected GM, so every route's own auth, validation and
campaign scoping apply. New routes become tools with no change here. Clients see two tools,
``search_tools`` and ``call_tool``, and look up the rest on demand.

In front of it, a gate answers 401 with ``resource_metadata`` and ``scope`` (so clients can
discover the authorization server) and 403 ``insufficient_scope`` when a read-only token calls
anything but a GET route (so clients can step up).

Nothing lives in process memory between requests: Cloud Run runs several
instances with two workers each.
"""

import contextlib
import contextvars
import datetime
import json
import logging
import re
from typing import Optional

import httpx2
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.providers.openapi import MCPType, OpenAPITool
from fastmcp.server.transforms.search import BM25SearchTransform
from mcp.types import ToolAnnotations
from starlette.types import Receive, Scope, Send

from ... import security
from ...config import get_settings
from ...database import get_db
from ..oauth import models as oauth_models
from ..oauth.server import active_admin
from ..oauth.tokens import SCOPE_READ, SCOPE_WRITE, decode_access_token, split_scopes

logger = logging.getLogger("app.mcp")

MAX_BODY_BYTES = 4 * 1024 * 1024
# Login machinery and debug routes are not campaign features; everything else under /api is a tool.
EXCLUDED_PATHS = re.compile(r"^/api/(auth|oauth|debug|mcp)(/|$)")
# Lifetime of the app token minted for each in-process API call.
CALL_TOKEN_SECONDS = 60


# ---------------------------------------------------------------------------
# DB access outside FastAPI's dependency injection
# ---------------------------------------------------------------------------

# Tests point this at their session the same way they override get_db.
db_provider = get_db


@contextlib.contextmanager
def open_db():
    gen = db_provider()
    db = next(gen)
    try:
        yield db
    finally:
        with contextlib.suppress(StopIteration):
            next(gen)


# ---------------------------------------------------------------------------
# Token verification
# ---------------------------------------------------------------------------

class Caller:
    """The verified MCP token, reduced to what a tool call needs."""

    def __init__(self, discord_id: str, campaign_id: int, scopes: list[str]):
        self.discord_id = discord_id
        self.campaign_id = campaign_id
        self.scopes = scopes


_caller: contextvars.ContextVar[Optional[Caller]] = contextvars.ContextVar("mcp_caller", default=None)


def verify_access_token(token: str) -> Optional[Caller]:
    """Signature, iss, aud, exp; then the grant must be live and the user still an active GM."""
    claims = decode_access_token(token)
    if not claims:
        return None
    with open_db() as db:
        grant = db.get(oauth_models.OAuthGrant, claims.get("grant_id"))
        if grant is None or grant.revoked_at is not None:
            return None
        try:
            user_id = int(claims["sub"])
        except (KeyError, TypeError, ValueError):
            return None
        if grant.user_id != user_id or grant.campaign_id != claims.get("campaign_id"):
            return None
        user = active_admin(db, user_id, grant.campaign_id)
        if user is None:
            return None
        return Caller(user.discord_id, grant.campaign_id, split_scopes(claims.get("scope")))


class _AsCaller(httpx2.Auth):
    """Signs each in-process API call as the connected GM with a short-lived campaign token,
    the same kind /api/auth issues, so the route's own checks decide what is allowed."""

    def auth_flow(self, request):
        caller = _caller.get()
        if caller is None:
            raise ToolError("Not authenticated.")
        if request.method != "GET" and SCOPE_WRITE not in caller.scopes:
            raise ToolError(f"This call needs the {SCOPE_WRITE} scope.")
        token = security.create_access_token(
            {"sub": caller.discord_id, "campaign_id": caller.campaign_id, "role": "admin", "via": "mcp"},
            expires_delta=datetime.timedelta(seconds=CALL_TOKEN_SECONDS),
        )
        request.headers["Authorization"] = f"Bearer {token}"
        # In-process calls skip the frontend proxy, so they carry its secret themselves.
        proxy_secret = get_settings().PROXY_SHARED_SECRET
        if proxy_secret:
            request.headers["X-Proxy-Secret"] = proxy_secret
        yield request


# ---------------------------------------------------------------------------
# Tools: the REST API
# ---------------------------------------------------------------------------

# Names of the tools that change data (every route but GET), filled when the server is built.
write_tools: set[str] = set()


def _route_type(route, default):
    if not route.path.startswith("/api/") or EXCLUDED_PATHS.match(route.path):
        return MCPType.EXCLUDE
    content = route.request_body.content_schema if route.request_body else {}
    if any(kind.startswith("multipart/") for kind in content):
        return MCPType.EXCLUDE  # file uploads: an MCP call can't carry the file
    return MCPType.TOOL


def _annotate(route, component) -> None:
    if not isinstance(component, OpenAPITool):
        return
    reads = route.method == "GET"
    component.annotations = ToolAnnotations(
        readOnlyHint=reads, destructiveHint=route.method == "DELETE", openWorldHint=False,
    )
    if not reads:
        write_tools.add(component.name)


def _tool_names(app) -> dict[str, str]:
    """operationId -> the route's function name (FastAPI's default id is "<name>_api_<path>_<method>")."""
    return {
        op["operationId"]: op["operationId"].split("_api_")[0]
        for methods in app.openapi()["paths"].values()
        for op in methods.values()
        if "_api_" in op.get("operationId", "")
    }


def build_server(app) -> FastMCP:
    write_tools.clear()
    server = FastMCP.from_fastapi(
        app,
        name="westmarches",
        mcp_names=_tool_names(app),
        route_map_fn=_route_type,
        mcp_component_fn=_annotate,
        httpx_client_kwargs={"auth": _AsCaller()},
        forward_client_headers=False,
        instructions=(
            "The West Marches campaign API for the campaign chosen when this connection was approved, "
            "acting as its GM. Find a call with search_tools, then run it with call_tool. "
            "Updates (PUT) replace the whole record: read it first and send every field back."
        ),
    )
    server.add_transform(BM25SearchTransform(max_results=8))
    return server


# ---------------------------------------------------------------------------
# ASGI wiring
# ---------------------------------------------------------------------------

def _allowed_hosts(settings) -> list[str]:
    from urllib.parse import urlparse

    hosts = ["localhost", "127.0.0.1"]
    public = urlparse(settings.public_origin)
    if public.hostname:
        hosts.append(public.hostname)
    hosts += [h.strip().lower() for h in settings.MCP_ALLOWED_HOSTS.split(",") if h.strip()]
    return hosts


def host_allowed(host_header: str, allowed: list[str]) -> bool:
    """DNS-rebinding guard. Ports are ignored; "*.example.com" matches any subdomain.
    Done here rather than by the SDK, whose list can't express Cloud Run's *.run.app host."""
    host = host_header.strip().lower()
    if host.startswith("["):
        host = host[1:host.find("]")] if "]" in host else host
    else:
        host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    if not host:
        return False
    for pattern in allowed:
        if pattern.startswith("*."):
            if host.endswith(pattern[1:]) and len(host) > len(pattern) - 1:
                return True
        elif host == pattern:
            return True
    return False


def origin_allowed(origin: str, settings) -> bool:
    """Browsers send Origin; MCP clients usually don't. Allow our own origin and localhost."""
    from urllib.parse import urlparse

    if not origin:
        return True
    if origin.rstrip("/") == settings.public_origin:
        return True
    parsed = urlparse(origin)
    return parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")


def _www_authenticate(error: Optional[str], scope: str, description: Optional[str] = None) -> str:
    settings = get_settings()
    from mcp.server.auth.routes import build_resource_metadata_url

    metadata_url = str(build_resource_metadata_url(settings.mcp_resource_url))
    parts = []
    if error:
        parts.append(f'error="{error}"')
    if description:
        parts.append(f'error_description="{description}"')
    parts.append(f'resource_metadata="{metadata_url}"')
    parts.append(f'scope="{scope}"')
    return "Bearer " + ", ".join(parts)


async def _send_json(send: Send, status: int, body: dict, headers: list[tuple[bytes, bytes]] = ()) -> None:
    payload = json.dumps(body).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode()), *headers],
    })
    await send({"type": "http.response.body", "body": payload})


def _called_tools(body: bytes) -> set[str]:
    """Tool names a JSON-RPC body calls, looking through the call_tool proxy."""
    try:
        message = json.loads(body)
    except ValueError:
        return set()
    messages = message if isinstance(message, list) else [message]
    names = set()
    for m in messages:
        if not (isinstance(m, dict) and m.get("method") == "tools/call"):
            continue
        params = m.get("params") or {}
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            continue
        names.add(params["name"])
        arguments = params.get("arguments")
        if params["name"] == "call_tool" and isinstance(arguments, dict) and isinstance(arguments.get("name"), str):
            names.add(arguments["name"])
    return names


class McpEndpoint:
    """ASGI app mounted at /api/mcp. Rebuilt on each app startup (a session manager runs once)."""

    def __init__(self):
        self._app = None
        self._server = None

    @contextlib.asynccontextmanager
    async def run(self, app):
        # The catalog is built once per process (routes don't change); its HTTP app once per startup.
        if self._server is None:
            self._server = build_server(app)
        self._app = self._server.http_app(
            path="/api/mcp",
            stateless_http=True,
            json_response=True,
            # Host/Origin are checked in __call__ (host_allowed / origin_allowed) instead.
            host_origin_protection=False,
        )
        async with self._app.lifespan(self._app):
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        settings = get_settings()
        if not settings.mcp_enabled or self._app is None:
            await _send_json(send, 503, {"error": "temporarily_unavailable",
                                         "error_description": "The MCP connector is not enabled on this server."})
            return

        headers = {k: v.decode("latin-1") for k, v in scope["headers"]}
        if not host_allowed(headers.get(b"host", ""), _allowed_hosts(settings)):
            await _send_json(send, 421, {"error": "misdirected_request", "error_description": "Invalid Host header"})
            return
        if not origin_allowed(headers.get(b"origin", ""), settings):
            await _send_json(send, 403, {"error": "forbidden", "error_description": "Invalid Origin header"})
            return

        auth = headers.get(b"authorization", "")
        token = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
        caller = verify_access_token(token) if token else None
        if caller is None:
            await _send_json(
                send, 401,
                {"error": "invalid_token", "error_description": "Authentication required"},
                [(b"www-authenticate", _www_authenticate("invalid_token" if token else None, SCOPE_READ).encode())],
            )
            return

        # Buffer the body so a write call with a read-only token gets a real 403 to step up on.
        buffer = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            buffer += message.get("body", b"")
            more = message.get("more_body", False)
            if len(buffer) > MAX_BODY_BYTES:
                await _send_json(send, 413, {"error": "request_too_large"})
                return
        body = bytes(buffer)

        if SCOPE_WRITE not in caller.scopes and _called_tools(body) & write_tools:
            await _send_json(
                send, 403,
                {"error": "insufficient_scope", "error_description": f"Required scope: {SCOPE_WRITE}"},
                [(b"www-authenticate", _www_authenticate(
                    "insufficient_scope", f"{SCOPE_READ} {SCOPE_WRITE}", f"Required scope: {SCOPE_WRITE}"
                ).encode())],
            )
            return

        replayed = False

        async def replay() -> dict:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        reset = _caller.set(caller)
        try:
            await self._app(scope, replay, send)
        finally:
            _caller.reset(reset)


endpoint = McpEndpoint()
