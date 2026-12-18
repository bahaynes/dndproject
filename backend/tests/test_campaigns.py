"""
Campaign endpoint integration tests.

Covers /setup, /available, /join, /login, and /mine paths.
These endpoints use global (pre-campaign) tokens and interact with the Discord
API, so Discord calls are mocked via httpx.AsyncClient patches.
"""
from unittest.mock import patch, AsyncMock
from app import security


# ---------------------------------------------------------------------------
# Helpers / mock infrastructure
# ---------------------------------------------------------------------------

def _global_token(discord_id: str, username: str = "TestUser", avatar: str = None) -> str:
    return security.create_access_token(
        data={"sub": discord_id, "type": "global", "username": username, "avatar": avatar}
    )


class _MockResponse:
    def __init__(self, status_code: int, data):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data


def _make_httpx_mock(responses: dict):
    """
    Returns an async context manager whose .get() dispatches by URL prefix.
    `responses` maps URL substrings to (status_code, data) tuples.
    """
    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, **kwargs):
            for key, (code, data) in responses.items():
                if key in url:
                    return _MockResponse(code, data)
            return _MockResponse(404, {})

    return _Client()


def _patch_campaigns_httpx(responses: dict):
    client = _make_httpx_mock(responses)
    return patch("app.modules.campaigns.router.httpx.AsyncClient", return_value=client)


# ---------------------------------------------------------------------------
# /api/campaigns/mine
# ---------------------------------------------------------------------------

class TestGetMyCampaigns:
    def test_returns_empty_list_for_new_user(self, client):
        token = _global_token("new_user_999")
        r = client.get("/api/campaigns/mine", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert r.json() == []

    def test_returns_campaign_user_is_member_of(self, client, db_session):
        from app.modules.campaigns import models as campaign_models
        from app.modules.auth import models as auth_models

        camp = campaign_models.Campaign(name="My Guild", discord_guild_id="guild_mine_1")
        db_session.add(camp)
        db_session.flush()

        user = auth_models.User(
            username="MineUser", discord_id="mine_discord_1", campaign_id=camp.id, role="player"
        )
        db_session.add(user)
        db_session.commit()

        token = _global_token("mine_discord_1", username="MineUser")
        r = client.get("/api/campaigns/mine", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["name"] == "My Guild"

    def test_rejects_missing_token(self, client):
        r = client.get("/api/campaigns/mine")
        assert r.status_code == 401

    def test_rejects_unauthenticated(self, client):
        r = client.get("/api/campaigns/mine")
        assert r.status_code == 401


# ---------------------------------------------------------------------------
# /api/campaigns/login
# ---------------------------------------------------------------------------

class TestLoginToCampaign:
    def test_returns_campaign_scoped_token(self, client, db_session):
        from app.modules.campaigns import models as campaign_models
        from app.modules.auth import models as auth_models

        camp = campaign_models.Campaign(name="Login Camp", discord_guild_id="guild_login_1")
        db_session.add(camp)
        db_session.flush()

        user = auth_models.User(
            username="LoginUser", discord_id="login_discord_1", campaign_id=camp.id, role="player"
        )
        db_session.add(user)
        db_session.commit()

        token = _global_token("login_discord_1")
        r = client.post(
            "/api/campaigns/login",
            json={"campaign_id": camp.id},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200
        body = r.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

    def test_rejects_non_member(self, client, db_session):
        from app.modules.campaigns import models as campaign_models

        camp = campaign_models.Campaign(name="Exclusive Camp", discord_guild_id="guild_excl_1")
        db_session.add(camp)
        db_session.commit()

        token = _global_token("outsider_discord_1")
        r = client.post(
            "/api/campaigns/login",
            json={"campaign_id": camp.id},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 403


# ---------------------------------------------------------------------------
# /api/campaigns/setup
# ---------------------------------------------------------------------------

class TestSetupCampaign:
    def _admin_token(self, discord_id: str) -> str:
        return _global_token(discord_id, username="AdminSetup")

    def test_creates_campaign_and_returns_token(self, client, db_session):
        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.ADMIN_DISCORD_IDS = "setup_admin_1"
            token = self._admin_token("setup_admin_1")
            r = client.post(
                "/api/campaigns/setup",
                json={"name": "New Campaign", "discord_guild_id": "guild_setup_1"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 200, r.text
        body = r.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

    def test_setup_binds_creator_as_admin_user(self, client, db_session):
        """Creator must get a User record in the new campaign with role=admin."""
        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.ADMIN_DISCORD_IDS = "setup_admin_2"
            token = self._admin_token("setup_admin_2")
            r = client.post(
                "/api/campaigns/setup",
                json={"name": "Bound Campaign", "discord_guild_id": "guild_setup_2"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 200, r.text

        from app.modules.auth import models as auth_models
        from app.modules.campaigns import models as campaign_models

        camp = db_session.query(campaign_models.Campaign).filter_by(
            discord_guild_id="guild_setup_2"
        ).first()
        assert camp is not None

        user = db_session.query(auth_models.User).filter_by(
            discord_id="setup_admin_2", campaign_id=camp.id
        ).first()
        assert user is not None
        assert user.role == "admin"

    def test_rejects_non_admin_discord_id(self, client):
        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.ADMIN_DISCORD_IDS = "real_admin_only"
            token = self._admin_token("some_random_user")
            r = client.post(
                "/api/campaigns/setup",
                json={"name": "Sneaky Campaign", "discord_guild_id": "guild_sneaky_1"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 403

    def test_rejects_duplicate_guild(self, client, db_session):
        from app.modules.campaigns import models as campaign_models

        camp = campaign_models.Campaign(name="Existing", discord_guild_id="guild_dup_1")
        db_session.add(camp)
        db_session.commit()

        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.ADMIN_DISCORD_IDS = "dup_admin_1"
            token = self._admin_token("dup_admin_1")
            r = client.post(
                "/api/campaigns/setup",
                json={"name": "Duplicate", "discord_guild_id": "guild_dup_1"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 400


# ---------------------------------------------------------------------------
# /api/campaigns/available
# ---------------------------------------------------------------------------

class TestAvailableCampaigns:
    def test_returns_campaigns_matching_user_guilds(self, client, db_session):
        from app.modules.campaigns import models as campaign_models

        camp = campaign_models.Campaign(name="Available Camp", discord_guild_id="guild_avail_1")
        db_session.add(camp)
        db_session.commit()

        discord_guilds = [{"id": "guild_avail_1"}, {"id": "guild_avail_other"}]
        with _patch_campaigns_httpx({"users/@me/guilds": (200, discord_guilds)}):
            token = _global_token("avail_discord_1")
            r = client.post(
                "/api/campaigns/available",
                json={"discord_token": "fake_discord_token"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["discord_guild_id"] == "guild_avail_1"

    def test_excludes_already_joined_campaigns(self, client, db_session):
        from app.modules.campaigns import models as campaign_models
        from app.modules.auth import models as auth_models

        camp = campaign_models.Campaign(name="Already Joined", discord_guild_id="guild_avail_2")
        db_session.add(camp)
        db_session.flush()

        user = auth_models.User(
            username="AlreadyIn", discord_id="avail_discord_2", campaign_id=camp.id, role="player"
        )
        db_session.add(user)
        db_session.commit()

        discord_guilds = [{"id": "guild_avail_2"}]
        with _patch_campaigns_httpx({"users/@me/guilds": (200, discord_guilds)}):
            token = _global_token("avail_discord_2")
            r = client.post(
                "/api/campaigns/available",
                json={"discord_token": "fake_discord_token"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 200
        assert r.json() == []

    def test_discord_api_failure_returns_400(self, client):
        with _patch_campaigns_httpx({"users/@me/guilds": (401, {})}):
            token = _global_token("avail_discord_3")
            r = client.post(
                "/api/campaigns/available",
                json={"discord_token": "bad_token"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 400


# ---------------------------------------------------------------------------
# /api/campaigns/join
# ---------------------------------------------------------------------------

class TestJoinCampaign:
    def test_player_can_join_with_player_role(self, client, db_session):
        from app.modules.campaigns import models as campaign_models

        camp = campaign_models.Campaign(
            name="Joinable Camp",
            discord_guild_id="guild_join_1",
            player_role_id="role_player_1",
            dm_role_id="role_dm_1",
        )
        db_session.add(camp)
        db_session.commit()

        member_data = {"roles": ["role_player_1"]}
        with _patch_campaigns_httpx({f"@me/guilds/guild_join_1/member": (200, member_data)}):
            token = _global_token("join_discord_1", username="JoinUser")
            r = client.post(
                "/api/campaigns/join",
                json={"discord_guild_id": "guild_join_1", "discord_access_token": "fake"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 200, r.text
        body = r.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

    def test_dm_joins_with_admin_role(self, client, db_session):
        from app.modules.campaigns import models as campaign_models
        from app.modules.auth import models as auth_models

        camp = campaign_models.Campaign(
            name="DM Camp",
            discord_guild_id="guild_join_2",
            player_role_id="role_player_2",
            dm_role_id="role_dm_2",
        )
        db_session.add(camp)
        db_session.commit()

        member_data = {"roles": ["role_dm_2"]}
        with _patch_campaigns_httpx({f"@me/guilds/guild_join_2/member": (200, member_data)}):
            token = _global_token("join_discord_2", username="DMUser")
            r = client.post(
                "/api/campaigns/join",
                json={"discord_guild_id": "guild_join_2", "discord_access_token": "fake"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 200, r.text

        user = db_session.query(auth_models.User).filter_by(
            discord_id="join_discord_2"
        ).first()
        assert user is not None
        assert user.role == "admin"

    def test_join_creates_user_record(self, client, db_session):
        from app.modules.campaigns import models as campaign_models
        from app.modules.auth import models as auth_models

        camp = campaign_models.Campaign(
            name="Record Camp",
            discord_guild_id="guild_join_3",
            player_role_id="role_player_3",
        )
        db_session.add(camp)
        db_session.commit()

        member_data = {"roles": ["role_player_3"]}
        with _patch_campaigns_httpx({"@me/guilds/guild_join_3/member": (200, member_data)}):
            token = _global_token("join_discord_3", username="NewPlayer")
            r = client.post(
                "/api/campaigns/join",
                json={"discord_guild_id": "guild_join_3", "discord_access_token": "fake"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 200, r.text

        user = db_session.query(auth_models.User).filter_by(discord_id="join_discord_3").first()
        assert user is not None
        assert user.campaign_id == camp.id

    def test_rejects_user_without_required_role(self, client, db_session):
        from app.modules.campaigns import models as campaign_models

        camp = campaign_models.Campaign(
            name="Strict Camp",
            discord_guild_id="guild_join_4",
            player_role_id="role_player_4",
            dm_role_id="role_dm_4",
        )
        db_session.add(camp)
        db_session.commit()

        member_data = {"roles": ["some_unrelated_role"]}
        with _patch_campaigns_httpx({"@me/guilds/guild_join_4/member": (200, member_data)}):
            token = _global_token("join_discord_4", username="Unauthorized")
            r = client.post(
                "/api/campaigns/join",
                json={"discord_guild_id": "guild_join_4", "discord_access_token": "fake"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 403

    def test_rejects_user_not_in_discord_server(self, client, db_session):
        from app.modules.campaigns import models as campaign_models

        camp = campaign_models.Campaign(
            name="Members Only",
            discord_guild_id="guild_join_5",
            player_role_id="role_player_5",
        )
        db_session.add(camp)
        db_session.commit()

        with _patch_campaigns_httpx({"@me/guilds/guild_join_5/member": (404, {})}):
            token = _global_token("join_discord_5", username="Ghost")
            r = client.post(
                "/api/campaigns/join",
                json={"discord_guild_id": "guild_join_5", "discord_access_token": "fake"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 403

    def test_returns_404_for_unknown_guild(self, client):
        token = _global_token("join_discord_6")
        r = client.post(
            "/api/campaigns/join",
            json={"discord_guild_id": "guild_nonexistent", "discord_access_token": "fake"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 404

    def test_discord_api_error_returns_400(self, client, db_session):
        from app.modules.campaigns import models as campaign_models

        camp = campaign_models.Campaign(
            name="Error Camp",
            discord_guild_id="guild_join_7",
            player_role_id="role_player_7",
        )
        db_session.add(camp)
        db_session.commit()

        # 500 from Discord (not 200 and not 404) should surface as 400
        with _patch_campaigns_httpx({"@me/guilds/guild_join_7/member": (500, {})}):
            token = _global_token("join_discord_7", username="ErrorUser")
            r = client.post(
                "/api/campaigns/join",
                json={"discord_guild_id": "guild_join_7", "discord_access_token": "fake"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 400

    def test_gm_role_name_joins_as_admin_when_dm_role_id_unset(self, client, db_session):
        from app.modules.campaigns import models as campaign_models
        from app.modules.auth import models as auth_models

        camp = campaign_models.Campaign(
            name="GM Tag Camp",
            discord_guild_id="guild_join_gm",
        )
        db_session.add(camp)
        db_session.commit()

        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.DISCORD_BOT_TOKEN = "bot_token"
            mock_settings.ADMIN_DISCORD_ROLE_NAMES = "GM,DM"
            with _patch_campaigns_httpx({
                "@me/guilds/guild_join_gm/member": (200, {"roles": ["role_gm_99"]}),
                "guilds/guild_join_gm/roles": (200, [{"id": "role_gm_99", "name": "GM"}]),
            }):
                token = _global_token("join_discord_gm", username="GMUser")
                r = client.post(
                    "/api/campaigns/join",
                    json={"discord_guild_id": "guild_join_gm", "discord_access_token": "fake"},
                    headers={"Authorization": f"Bearer {token}"},
                )
        assert r.status_code == 200, r.text

        user = db_session.query(auth_models.User).filter_by(
            discord_id="join_discord_gm"
        ).first()
        assert user is not None
        assert user.role == "admin"


class TestJoinWithoutBot:
    """Joining reads the user's own roles (guilds.members.read): the server needs no bot."""

    def _camp(self, db_session, guild, **roles):
        from app.modules.campaigns import models as campaign_models
        camp = campaign_models.Campaign(name=f"Camp {guild}", discord_guild_id=guild, **roles)
        db_session.add(camp)
        db_session.commit()
        return camp

    def _join(self, client, guild, discord_id, settings_patch=None):
        token = _global_token(discord_id, username=discord_id)
        return client.post(
            "/api/campaigns/join",
            json={"discord_guild_id": guild, "discord_access_token": "user-oauth-token"},
            headers={"Authorization": f"Bearer {token}"},
        )

    def _user(self, db_session, discord_id):
        from app.modules.auth import models as auth_models
        return db_session.query(auth_models.User).filter_by(discord_id=discord_id).first()

    def test_any_member_joins_as_player_when_no_player_role_set(self, client, db_session):
        self._camp(db_session, "g_open")
        with patch("app.modules.campaigns.router.settings") as s:
            s.DISCORD_BOT_TOKEN = ""
            s.ADMIN_DISCORD_IDS = ""
            s.ADMIN_DISCORD_ROLE_NAMES = "GM,DM"
            with _patch_campaigns_httpx({"@me/guilds/g_open/member": (200, {"roles": []})}):
                r = self._join(client, "g_open", "open_player")
        assert r.status_code == 200, r.text
        assert self._user(db_session, "open_player").role == "player"

    def test_non_member_rejected_even_with_no_player_role(self, client, db_session):
        self._camp(db_session, "g_open2")
        with patch("app.modules.campaigns.router.settings") as s:
            s.DISCORD_BOT_TOKEN = ""
            s.ADMIN_DISCORD_IDS = ""
            s.ADMIN_DISCORD_ROLE_NAMES = "GM,DM"
            with _patch_campaigns_httpx({"@me/guilds/g_open2/member": (404, {})}):
                r = self._join(client, "g_open2", "stranger")
        assert r.status_code == 403
        assert self._user(db_session, "stranger") is None

    def test_site_admin_joins_as_admin_without_dm_role(self, client, db_session):
        self._camp(db_session, "g_site", player_role_id="r_player", dm_role_id="r_dm")
        with patch("app.modules.campaigns.router.settings") as s:
            s.DISCORD_BOT_TOKEN = ""
            s.ADMIN_DISCORD_IDS = "site_owner, other"
            s.ADMIN_DISCORD_ROLE_NAMES = "GM,DM"
            with _patch_campaigns_httpx({"@me/guilds/g_site/member": (200, {"roles": []})}):
                r = self._join(client, "g_site", "site_owner")
        assert r.status_code == 200, r.text
        assert self._user(db_session, "site_owner").role == "admin"

    def test_player_role_still_gates_when_set(self, client, db_session):
        self._camp(db_session, "g_gated", player_role_id="r_player")
        with patch("app.modules.campaigns.router.settings") as s:
            s.DISCORD_BOT_TOKEN = ""
            s.ADMIN_DISCORD_IDS = ""
            s.ADMIN_DISCORD_ROLE_NAMES = "GM,DM"
            with _patch_campaigns_httpx({"@me/guilds/g_gated/member": (200, {"roles": ["r_other"]})}):
                r = self._join(client, "g_gated", "wrong_role")
        assert r.status_code == 403

    def test_missing_scope_asks_to_log_in_again(self, client, db_session):
        # Tokens issued before guilds.members.read was requested get 401/403 from Discord.
        self._camp(db_session, "g_scope")
        with patch("app.modules.campaigns.router.settings") as s:
            s.DISCORD_BOT_TOKEN = ""
            s.ADMIN_DISCORD_IDS = ""
            s.ADMIN_DISCORD_ROLE_NAMES = "GM,DM"
            with _patch_campaigns_httpx({"@me/guilds/g_scope/member": (403, {})}):
                r = self._join(client, "g_scope", "old_token")
        assert r.status_code == 400
        assert "log in again" in r.json()["detail"]


# ---------------------------------------------------------------------------
# /api/campaigns/discord/guilds
# ---------------------------------------------------------------------------

class TestDiscordGuilds:
    def _admin_token(self, discord_id: str) -> str:
        return _global_token(discord_id, username="AdminGuilds")

    def test_lists_every_server_with_managed_ones_first(self, client):
        # No Discord permission or bot needed: being a site admin is the gate.
        guilds = [
            {"id": "g_member", "name": "Just A Member", "permissions": "0"},
            {"id": "g_manage", "name": "Has Manage", "permissions": str(0x20)},
            {"id": "g_admin", "name": "Has Admin", "permissions": str(0x8)},
        ]
        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.ADMIN_DISCORD_IDS = "guilds_admin_1"
            mock_settings.DISCORD_BOT_TOKEN = ""
            with _patch_campaigns_httpx({"users/@me/guilds": (200, guilds)}):
                token = self._admin_token("guilds_admin_1")
                r = client.post(
                    "/api/campaigns/discord/guilds",
                    json={"discord_token": "fake"},
                    headers={"Authorization": f"Bearer {token}"},
                )
        assert r.status_code == 200
        assert [g["id"] for g in r.json()] == ["g_manage", "g_admin", "g_member"]

    def test_rejects_non_admin(self, client):
        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.ADMIN_DISCORD_IDS = "real_admin_only"
            token = self._admin_token("not_an_admin")
            r = client.post(
                "/api/campaigns/discord/guilds",
                json={"discord_token": "fake"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 403

    def test_discord_api_failure_returns_400(self, client):
        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.ADMIN_DISCORD_IDS = "guilds_admin_2"
            with _patch_campaigns_httpx({"users/@me/guilds": (401, {})}):
                token = self._admin_token("guilds_admin_2")
                r = client.post(
                    "/api/campaigns/discord/guilds",
                    json={"discord_token": "bad"},
                    headers={"Authorization": f"Bearer {token}"},
                )
        assert r.status_code == 400


# ---------------------------------------------------------------------------
# /api/campaigns/current/* (role mapping & member management)
# ---------------------------------------------------------------------------

class TestCampaignRoleSettings:
    def _campaign_token(self, discord_id: str, campaign_id: int, role: str) -> str:
        return security.create_access_token(
            data={"sub": discord_id, "campaign_id": campaign_id, "role": role}
        )

    def _seed_campaign_and_users(self, db_session):
        from app.modules.campaigns import models as campaign_models
        from app.modules.auth import models as auth_models

        camp = campaign_models.Campaign(
            name="Settings Camp",
            discord_guild_id="guild_settings_1",
            dm_role_id="r_dm",
            player_role_id="r_player",
        )
        db_session.add(camp)
        db_session.flush()

        admin = auth_models.User(
            username="AdminGM",
            discord_id="settings_admin_1",
            campaign_id=camp.id,
            role="admin",
        )
        player = auth_models.User(
            username="HeroPlayer",
            discord_id="settings_player_1",
            campaign_id=camp.id,
            role="player",
        )
        db_session.add_all([admin, player])
        db_session.commit()
        return camp, admin, player

    def test_admin_can_list_discord_roles_sorted_without_everyone(self, client, db_session):
        camp, admin, _ = self._seed_campaign_and_users(db_session)
        token = self._campaign_token(admin.discord_id, camp.id, "admin")

        discord_roles = [
            {"id": "guild_settings_1", "name": "@everyone", "position": 0, "color": 0},
            {"id": "r_player", "name": "Adventurer", "position": 1, "color": 123},
            {"id": "r_dm", "name": "GM", "position": 5, "color": 456},
        ]
        with patch("app.modules.campaigns.router.settings") as mock_settings:
            mock_settings.DISCORD_BOT_TOKEN = "bot_token"
            with _patch_campaigns_httpx({"guilds/guild_settings_1/roles": (200, discord_roles)}):
                r = client.get(
                    "/api/campaigns/current/discord-roles",
                    headers={"Authorization": f"Bearer {token}"},
                )

        assert r.status_code == 200, r.text
        data = r.json()
        assert data["bot_connected"] is True
        assert data["dm_role_id"] == "r_dm"
        assert data["player_role_id"] == "r_player"
        assert [role["name"] for role in data["roles"]] == ["GM", "Adventurer"]

    def test_player_rejected_from_role_settings(self, client, db_session):
        camp, _, player = self._seed_campaign_and_users(db_session)
        token = self._campaign_token(player.discord_id, camp.id, "player")

        r = client.get(
            "/api/campaigns/current/discord-roles",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 403

    def test_admin_can_update_campaign_roles(self, client, db_session):
        camp, admin, _ = self._seed_campaign_and_users(db_session)
        token = self._campaign_token(admin.discord_id, camp.id, "admin")

        r = client.put(
            "/api/campaigns/current/roles",
            json={"dm_role_id": "new_dm_role", "player_role_id": ""},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["dm_role_id"] == "new_dm_role"
        assert data["player_role_id"] is None

    def test_admin_can_list_and_promote_member_but_not_self_demote(self, client, db_session):
        camp, admin, player = self._seed_campaign_and_users(db_session)
        token = self._campaign_token(admin.discord_id, camp.id, "admin")

        list_res = client.get(
            "/api/campaigns/current/members",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert list_res.status_code == 200
        assert len(list_res.json()) == 2

        promote_res = client.put(
            f"/api/campaigns/current/members/{player.id}/role",
            json={"role": "admin"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert promote_res.status_code == 200
        assert promote_res.json()["role"] == "admin"

        self_demote_res = client.put(
            f"/api/campaigns/current/members/{admin.id}/role",
            json={"role": "player"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert self_demote_res.status_code == 400


# ---------------------------------------------------------------------------
# /api/campaigns/bot-invite-url
# ---------------------------------------------------------------------------


class TestBotInviteUrl:
    def test_returns_bot_invite_url_when_configured(self, client):
        with patch("app.modules.campaigns.router.settings.DISCORD_CLIENT_ID", "1234567890"):
            r = client.get("/api/campaigns/bot-invite-url")
        assert r.status_code == 200
        assert r.json() == {
            "url": "https://discord.com/oauth2/authorize?client_id=1234567890&scope=bot&permissions=0"
        }

    def test_returns_503_when_client_id_unconfigured(self, client):
        with patch("app.modules.campaigns.router.settings.DISCORD_CLIENT_ID", ""):
            r = client.get("/api/campaigns/bot-invite-url")
        assert r.status_code == 503
