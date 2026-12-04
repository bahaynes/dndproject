"""MCP resource server at /api/mcp: auth gate, scopes, tools, campaign scoping."""
import datetime
import json
from unittest.mock import patch

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.modules.auth import models as auth_models
from app.modules.mcp import server as mcp_server
from app.modules.missions import models as mission_models
from app.modules.oauth import models as oauth_models
from app.modules.oauth import server as oauth_server
from app.modules.oauth.tokens import utcnow

HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": "2025-06-18",
}


@pytest.fixture
def mcp_client(db_session):
    def provider():
        yield db_session

    original = mcp_server.db_provider
    mcp_server.db_provider = provider
    from app.dependencies import get_db
    app.dependency_overrides[get_db] = provider
    # The MCP transport only accepts known Host headers; TestClient's default "testserver" isn't one.
    with TestClient(app, base_url="http://localhost:8000") as c:
        yield c
    mcp_server.db_provider = original
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def gm(db_session, campaign):
    user = auth_models.User(username="GM", discord_id="gm_1", campaign_id=campaign.id, role="admin")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _token(db_session, user, scopes="board:read board:write"):
    grant = oauth_models.OAuthGrant(
        user_id=user.id, campaign_id=user.campaign_id, client_id="https://client.example.com/c.json",
        scopes=scopes, resource=get_settings().mcp_resource_url, created_at=utcnow(),
    )
    db_session.add(grant)
    db_session.flush()
    tokens = oauth_server.issue_tokens(db_session, grant, scopes)
    db_session.commit()
    return tokens["access_token"], grant


def _rpc(client, token, method, params=None, *, raw=False):
    headers = dict(HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    r = client.post("/api/mcp", json=body, headers=headers)
    return r if raw else r.json()


def _call(client, token, tool_name, **arguments):
    data = _rpc(client, token, "tools/call", {"name": tool_name, "arguments": arguments})
    result = data["result"]
    return result


def _ok(result):
    assert not result.get("isError"), result
    structured = result.get("structuredContent")
    if structured is not None:
        return structured.get("result", structured)
    return json.loads(result["content"][0]["text"])


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------

class TestAuthGate:
    def test_missing_token_gets_401_with_resource_metadata(self, mcp_client):
        r = _rpc(mcp_client, None, "tools/list", raw=True)
        assert r.status_code == 401
        header = r.headers["www-authenticate"]
        assert 'resource_metadata="http://localhost:8000/.well-known/oauth-protected-resource/api/mcp"' in header
        assert 'scope="board:read"' in header

    def test_frontend_jwt_rejected(self, mcp_client, admin_auth_headers):
        token = admin_auth_headers["Authorization"].split(" ", 1)[1]
        r = _rpc(mcp_client, token, "tools/list", raw=True)
        assert r.status_code == 401
        assert 'error="invalid_token"' in r.headers["www-authenticate"]

    def test_wrong_audience_rejected(self, mcp_client, db_session, gm):
        _, grant = _token(db_session, gm)
        settings = get_settings()
        forged = jwt.encode(
            {
                "iss": settings.public_origin, "sub": str(gm.id), "aud": "https://elsewhere.example.com/mcp",
                "campaign_id": gm.campaign_id, "client_id": grant.client_id, "grant_id": grant.id,
                "scope": "board:read", "typ": "mcp_access",
                "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5),
            },
            settings.mcp_token_secret, algorithm="HS256",
        )
        assert _rpc(mcp_client, forged, "tools/list", raw=True).status_code == 401

    def test_mcp_token_rejected_by_the_rest_of_the_api(self, mcp_client, db_session, gm):
        token, _ = _token(db_session, gm)
        r = mcp_client.get("/api/missions/", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401

    def test_revoked_grant_rejected(self, mcp_client, db_session, gm):
        token, grant = _token(db_session, gm)
        grant.revoked_at = utcnow()
        db_session.commit()
        assert _rpc(mcp_client, token, "tools/list", raw=True).status_code == 401

    def test_demoted_gm_rejected(self, mcp_client, db_session, gm):
        token, _ = _token(db_session, gm)
        gm.role = "player"
        db_session.commit()
        assert _rpc(mcp_client, token, "tools/list", raw=True).status_code == 401

    def test_write_with_read_token_gets_403_insufficient_scope(self, mcp_client, db_session, gm):
        token, _ = _token(db_session, gm, scopes="board:read")
        for params in (
            {"name": "create_mission", "arguments": {"name": "X"}},
            {"name": "call_tool", "arguments": {"name": "create_mission", "arguments": {"name": "X"}}},
        ):
            r = _rpc(mcp_client, token, "tools/call", params, raw=True)
            assert r.status_code == 403
            header = r.headers["www-authenticate"]
            assert 'error="insufficient_scope"' in header
            assert 'scope="board:read board:write"' in header
        assert db_session.query(mission_models.Mission).count() == 0

    def test_read_call_with_read_token_allowed(self, mcp_client, db_session, gm):
        token, _ = _token(db_session, gm, scopes="board:read")
        assert _ok(_call(mcp_client, token, "read_missions")) == []

    def test_unknown_host_refused(self, db_session, gm):
        token, _ = _token(db_session, gm)

        def provider():
            yield db_session

        mcp_server.db_provider = provider
        try:
            with TestClient(app, base_url="http://evil.example.com") as c:
                r = _rpc(c, token, "tools/list", raw=True)
        finally:
            mcp_server.db_provider = mcp_server.get_db
        assert r.status_code == 421

    def test_disabled_in_production_without_secret(self, mcp_client):
        settings = get_settings()
        with patch.object(settings, "APP_ENV", "production"), patch.object(settings, "MCP_TOKEN_SECRET", ""):
            assert _rpc(mcp_client, None, "tools/list", raw=True).status_code == 503
            assert mcp_client.get("/.well-known/oauth-authorization-server").status_code == 503


# ---------------------------------------------------------------------------
# Tools: the REST API, called in-process as the GM
# ---------------------------------------------------------------------------

def _mission(db_session, campaign_id, **kw):
    m = mission_models.Mission(name=kw.pop("name", "M"), campaign_id=campaign_id, **kw)
    db_session.add(m)
    db_session.commit()
    db_session.refresh(m)
    return m


class TestTools:
    def test_catalog_is_search_and_call(self, mcp_client, db_session, gm):
        token, _ = _token(db_session, gm)
        names = {t["name"] for t in _rpc(mcp_client, token, "tools/list")["result"]["tools"]}
        assert names == {"search_tools", "call_tool"}

    def test_search_finds_routes_by_function_name(self, mcp_client, db_session, gm):
        token, _ = _token(db_session, gm)
        found = _ok(_call(mcp_client, token, "search_tools", query="create card"))
        assert "create_card" in json.dumps(found)

    def test_login_and_debug_routes_are_not_tools(self, db_session, gm):
        from app.modules.mcp.server import build_server
        build_server(app)
        assert not any(n.startswith(("discord_", "dev_token", "debug_")) for n in mcp_server.write_tools)
        assert "create_mission" in mcp_server.write_tools
        assert "read_missions" not in mcp_server.write_tools

    def test_calls_run_as_the_gm_and_stay_in_the_campaign(self, mcp_client, db_session, gm, campaign):
        from app.modules.campaigns import models as campaign_models
        other = campaign_models.Campaign(name="Other", discord_guild_id="other_guild")
        db_session.add(other)
        db_session.commit()
        _mission(db_session, campaign.id, name="Visible")
        _mission(db_session, campaign.id, name="Hidden", is_discoverable=False)
        foreign = _mission(db_session, other.id, name="Elsewhere")
        token, _ = _token(db_session, gm)
        names = {m["name"] for m in _ok(_call(mcp_client, token, "read_missions", include_hidden=True))}
        assert names == {"Visible", "Hidden"}  # a GM sees hidden missions; other campaigns stay out
        assert _call(mcp_client, token, "read_mission", mission_id=foreign.id)["isError"] is True

    def test_create_via_call_tool_uses_route_validation(self, mcp_client, db_session, gm, campaign):
        token, _ = _token(db_session, gm)
        created = _ok(_call(mcp_client, token, "call_tool", name="create_mission",
                            arguments={"name": "Into the Barrow", "is_discoverable": False,
                                       "foundry_module": "oneshot-into-the-barrow"}))
        assert created["is_discoverable"] is False
        assert created["foundry_module"] == "oneshot-into-the-barrow"
        bad = _call(mcp_client, token, "create_mission", name="X", foundry_module="../../etc")
        assert bad["isError"] is True

    def test_demoted_between_calls_is_refused_by_the_route(self, mcp_client, db_session, gm):
        # The gate re-checks GM status on every request; the route's own admin check stands behind it.
        token, _ = _token(db_session, gm)
        with patch.object(mcp_server, "verify_access_token",
                          return_value=mcp_server.Caller("someone_else", gm.campaign_id, ["board:read", "board:write"])):
            result = _call(mcp_client, token, "create_mission", name="X")
        assert result["isError"] is True
        assert db_session.query(mission_models.Mission).count() == 0

    def test_calls_pass_the_proxy_secret_check(self, mcp_client, db_session, gm):
        # Production rejects /api requests without the frontend proxy's secret; in-process calls send it.
        token, _ = _token(db_session, gm)
        settings = get_settings()
        with patch.object(settings, "PROXY_SHARED_SECRET", "proxy-secret-for-test"):
            assert mcp_client.get("/api/missions/").status_code == 403  # the check is really on
            # The proxy adds the header to the outer request; client headers are not forwarded inward.
            mcp_client.headers["X-Proxy-Secret"] = "proxy-secret-for-test"
            try:
                result = _call(mcp_client, token, "read_missions")
            finally:
                del mcp_client.headers["X-Proxy-Secret"]
        assert _ok(result) == []

    def test_landing_page_settings_via_mcp(self, mcp_client, db_session, gm, campaign):
        token, _ = _token(db_session, gm)
        current = _ok(_call(mcp_client, token, "get_current_landing_page"))
        assert "cards" in current
        card = _ok(_call(mcp_client, token, "create_card", section="places", title="Rattleguard", body="A town."))
        assert [c["title"] for c in card["cards"]] == ["Rattleguard"]


class TestHostCheck:
    @pytest.mark.parametrize("host,ok", [
        ("westmarches.bahaynes.com", True),
        ("westmarches.bahaynes.com:443", True),
        ("dnd-backend-yh7tabjahq-uc.a.run.app", True),
        ("run.app", False),
        ("evilrun.app", False),
        ("localhost:8000", True),
        ("[::1]:8000", False),
        ("attacker.example.com", False),
        ("", False),
    ])
    def test_host_allowed(self, host, ok):
        allowed = ["localhost", "127.0.0.1", "westmarches.bahaynes.com", "*.run.app"]
        assert mcp_server.host_allowed(host, allowed) is ok

    def test_browser_origin_from_elsewhere_refused(self, mcp_client, db_session, gm):
        token, _ = _token(db_session, gm)
        r = mcp_client.post(
            "/api/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={**HEADERS, "Authorization": f"Bearer {token}", "Origin": "https://evil.example.com"},
        )
        assert r.status_code == 403
