"""Integration tests for custom campaign landing pages."""

from datetime import datetime, timedelta, timezone
from io import BytesIO

from PIL import Image

from app.modules.campaigns import models as campaign_models
from app.modules.characters import models as char_models
from app.modules.factions import models as faction_models
from app.modules.landing import service as landing_service
from app.modules.maps import models as map_models
from app.modules.maps.storage import LocalMapLayerStorage
from app.modules.missions import models as mission_models
from app.modules.sessions import models as session_models
from conftest import _create_user_with_token


def _make_image_bytes(fmt: str = "PNG", size: tuple[int, int] = (320, 180), mode: str = "RGB") -> bytes:
    buf = BytesIO()
    img = Image.new(mode, size, color=(212, 168, 83))
    img.save(buf, format=fmt)
    return buf.getvalue()


def _create_other_campaign(db_session, name: str = "Second Campaign", guild_id: str = "999888777"):
    camp = campaign_models.Campaign(name=name, discord_guild_id=guild_id)
    db_session.add(camp)
    db_session.commit()
    db_session.refresh(camp)
    _, token = _create_user_with_token(
        db_session, f"admin_{guild_id}", f"{name} DM", "admin", camp.id
    )
    return camp, {"Authorization": f"Bearer {token}"}


class TestLandingAuthAndDefaults:
    def test_admin_endpoints_require_admin_role(self, client, campaign, player_auth_headers):
        assert client.get("/api/landing/current").status_code == 401
        assert client.put("/api/landing/current", json={}).status_code == 401
        assert client.get("/api/landing/current/hero-image").status_code == 401
        assert client.delete("/api/landing/current/hero-image").status_code == 401

        assert client.get("/api/landing/current", headers=player_auth_headers).status_code == 403
        assert (
            client.put("/api/landing/current", json={}, headers=player_auth_headers).status_code
            == 403
        )
        assert (
            client.post(
                "/api/landing/current/hero-image",
                files={"file": ("hero.png", _make_image_bytes(), "image/png")},
                headers=player_auth_headers,
            ).status_code
            == 403
        )
        assert (
            client.delete("/api/landing/current/hero-image", headers=player_auth_headers).status_code
            == 403
        )

    def test_unsaved_default_admin_response(self, client, campaign, admin_auth_headers):
        res = client.get("/api/landing/current", headers=admin_auth_headers)
        assert res.status_code == 200
        body = res.json()
        assert body["campaign_id"] == campaign.id
        assert body["campaign_name"] == "Test Campaign"
        assert body["is_published"] is False
        assert body["is_primary"] is False
        assert body["has_hero_image"] is False
        assert body["public_hero_image_url"] is None
        assert body["show_upcoming_sessions"] is True
        assert body["show_factions"] is True
        assert body["show_world_stats"] is True
        assert body["show_how_it_works"] is True

    def test_public_endpoints_return_404_when_unset_or_unpublished(
        self, client, campaign, admin_auth_headers
    ):
        assert client.get("/api/landing/primary").status_code == 404
        assert client.get("/api/landing/by-slug/rattleguard").status_code == 404

        draft_res = client.put(
            "/api/landing/current",
            json={
                "slug": "rattleguard",
                "is_published": False,
                "is_primary": False,
                "title": "Rattleguard",
            },
            headers=admin_auth_headers,
        )
        assert draft_res.status_code == 200
        assert client.get("/api/landing/by-slug/rattleguard").status_code == 404
        assert client.get("/api/landing/primary").status_code == 404


class TestLandingValidationAndPrimarySwitching:
    def test_publish_and_primary_constraints(self, client, campaign, admin_auth_headers):
        res_no_slug = client.put(
            "/api/landing/current",
            json={"is_published": True, "slug": None},
            headers=admin_auth_headers,
        )
        assert res_no_slug.status_code == 400

        res_primary_unpub = client.put(
            "/api/landing/current",
            json={"slug": "rattleguard", "is_published": False, "is_primary": True},
            headers=admin_auth_headers,
        )
        assert res_primary_unpub.status_code == 400

    def test_slug_validation_and_reserved_words(self, client, campaign, admin_auth_headers):
        for bad_slug in ["a", "bad_slug", "-leading", "trailing-", "two--hyphens", "bad slug", "login", "admin", "api"]:
            res = client.put(
                "/api/landing/current",
                json={"slug": bad_slug, "is_published": False},
                headers=admin_auth_headers,
            )
            assert res.status_code == 422, f"Expected 422 for slug {bad_slug!r}, got {res.status_code}"

    def test_discord_invite_url_validation(self, client, campaign, admin_auth_headers):
        for bad_url in [
            "javascript:alert(1)",
            "http://discord.gg/abc123",
            "https://evil.example/invite/abc123",
            "https://discord.gg/",
        ]:
            res = client.put(
                "/api/landing/current",
                json={"discord_invite_url": bad_url},
                headers=admin_auth_headers,
            )
            assert res.status_code == 422, f"Expected 422 for invite {bad_url!r}"

        for good_url in [
            "https://discord.gg/rattleguard-123",
            "https://discord.com/invite/AbCdEf12",
            "   ",
        ]:
            res = client.put(
                "/api/landing/current",
                json={"discord_invite_url": good_url},
                headers=admin_auth_headers,
            )
            assert res.status_code == 200
            expected = None if not good_url.strip() else good_url.strip()
            assert res.json()["discord_invite_url"] == expected

    def test_duplicate_slug_and_atomic_primary_switch(
        self, client, db_session, campaign, admin_auth_headers
    ):
        camp_b, camp_b_headers = _create_other_campaign(db_session, name="Highspire Guild", guild_id="777111222")

        res_a = client.put(
            "/api/landing/current",
            json={
                "slug": "RattleGuard",
                "is_published": True,
                "is_primary": True,
                "title": "Rattleguard Frontier",
            },
            headers=admin_auth_headers,
        )
        assert res_a.status_code == 200
        assert res_a.json()["slug"] == "rattleguard"

        # Duplicate slug on Campaign B returns 409
        res_dup = client.put(
            "/api/landing/current",
            json={"slug": "rattleguard", "is_published": True},
            headers=camp_b_headers,
        )
        assert res_dup.status_code == 409

        # Promote Campaign B to primary
        res_b = client.put(
            "/api/landing/current",
            json={
                "slug": "highspire",
                "is_published": True,
                "is_primary": True,
                "title": "Highspire Tables",
            },
            headers=camp_b_headers,
        )
        assert res_b.status_code == 200
        assert res_b.json()["is_primary"] is True

        # Public /primary now returns Campaign B
        primary = client.get("/api/landing/primary")
        assert primary.status_code == 200
        assert primary.json()["slug"] == "highspire"
        assert primary.json()["title"] == "Highspire Tables"

        # Campaign A's primary flag was cleared and sees Campaign B as primary
        a_current = client.get("/api/landing/current", headers=admin_auth_headers).json()
        assert a_current["is_primary"] is False
        assert a_current["current_primary_campaign_name"] == "Highspire Guild"
        assert camp_b.name == "Highspire Guild"


class TestPublicTeasersAndIsolation:
    def test_public_payload_respects_toggles_scoping_and_privacy(
        self, client, db_session, campaign, admin_auth_headers
    ):
        other_camp, _ = _create_other_campaign(db_session, name="Secret Other Camp", guild_id="555444333")
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        # Characters (2 Active, 1 Dead in main campaign; 1 Active in other campaign)
        for idx, status_val in enumerate(["Active", "Active", "Dead"]):
            db_session.add(
                char_models.Character(
                    name=f"PrivateHero{idx}",
                    campaign_id=campaign.id,
                    status=status_val,
                )
            )
        db_session.add(
            char_models.Character(
                name="OtherHero",
                campaign_id=other_camp.id,
                status="Active",
            )
        )

        # Maps & hexes
        hmap = map_models.HexMap(name="High Fjords", campaign_id=campaign.id)
        other_map = map_models.HexMap(name="Other Map", campaign_id=other_camp.id)
        db_session.add_all([hmap, other_map])
        db_session.flush()
        db_session.add_all([
            map_models.Hex(map_id=hmap.id, q=0, r=0, is_discovered=True),
            map_models.Hex(map_id=hmap.id, q=1, r=0, is_discovered=True),
            map_models.Hex(map_id=hmap.id, q=0, r=1, is_discovered=False),
            map_models.Hex(map_id=other_map.id, q=0, r=0, is_discovered=True),
        ])

        # Factions (should never expose level or events)
        db_session.add(
            faction_models.FactionReputation(
                campaign_id=campaign.id,
                faction_name="Lamplighters",
                level=-3,
                color="#D4A853",
                description="Keepers of the brazier ring.",
            )
        )
        db_session.add(
            faction_models.FactionReputation(
                campaign_id=other_camp.id,
                faction_name="Other Syndicate",
                level=4,
                description="Should not leak.",
            )
        )

        # Missions (1 discoverable, 1 hidden)
        pub_mission = mission_models.Mission(
            name="Clear the Salt Mine",
            campaign_id=campaign.id,
            is_discoverable=True,
            status="Available",
        )
        hidden_mission = mission_models.Mission(
            name="Secret Cult Ritual",
            campaign_id=campaign.id,
            is_discoverable=False,
            status="Available",
        )
        db_session.add_all([pub_mission, hidden_mission])
        db_session.flush()

        # Characters to seat in upcoming session #1 (verify selectinload + limit(6))
        seated_chars = (
            db_session.query(char_models.Character)
            .filter(
                char_models.Character.campaign_id == campaign.id,
                char_models.Character.status == "Active",
            )
            .all()
        )

        first_session = session_models.GameSession(
            name="Expedition 1",
            session_date=now + timedelta(days=1),
            status="Open",
            max_players=4,
            confirmed_mission_id=pub_mission.id,
            campaign_id=campaign.id,
        )
        first_session.players.extend(seated_chars[:2])
        db_session.add(first_session)

        second_session = session_models.GameSession(
            name="Expedition 2",
            session_date=now + timedelta(days=2),
            status="Confirmed",
            max_players=4,
            confirmed_mission_id=hidden_mission.id,
            campaign_id=campaign.id,
        )
        db_session.add(second_session)

        for i in range(3, 8):
            db_session.add(
                session_models.GameSession(
                    name=f"Expedition {i}",
                    session_date=now + timedelta(days=i),
                    status="Scheduled",
                    max_players=5,
                    campaign_id=campaign.id,
                )
            )

        # Past, Completed, Cancelled, and Other-Campaign sessions
        db_session.add_all([
            session_models.GameSession(
                name="Past Open",
                session_date=now - timedelta(days=2),
                status="Open",
                campaign_id=campaign.id,
            ),
            session_models.GameSession(
                name="Done Run",
                session_date=now - timedelta(days=5),
                status="Completed",
                campaign_id=campaign.id,
            ),
            session_models.GameSession(
                name="Cancelled Run",
                session_date=now + timedelta(days=10),
                status="Cancelled",
                campaign_id=campaign.id,
            ),
            session_models.GameSession(
                name="Other Campaign Session",
                session_date=now + timedelta(days=1),
                status="Open",
                campaign_id=other_camp.id,
            ),
        ])
        db_session.commit()

        # Publish landing page with all sections enabled
        res_put = client.put(
            "/api/landing/current",
            json={
                "slug": "rattleguard",
                "is_published": True,
                "is_primary": True,
                "title": "Rattleguard",
                "tagline": "Stay behind the braziers after dark.",
                "body_markdown": "## Welcome\nBring torches.",
                "discord_invite_url": "https://discord.gg/rattleguard",
                "show_upcoming_sessions": True,
                "show_factions": True,
                "show_world_stats": True,
                "show_how_it_works": True,
            },
            headers=admin_auth_headers,
        )
        assert res_put.status_code == 200

        pub_res = client.get("/api/landing/by-slug/RATTLEGUARD")
        assert pub_res.status_code == 200
        pub = pub_res.json()

        # 6 upcoming sessions returned (selectinload didn't truncate at <6 due to joined players)
        assert len(pub["upcoming_sessions"]) == 6
        assert [s["name"] for s in pub["upcoming_sessions"]] == [
            "Expedition 1",
            "Expedition 2",
            "Expedition 3",
            "Expedition 4",
            "Expedition 5",
            "Expedition 6",
        ]
        assert pub["upcoming_sessions"][0]["seats_taken"] == 2
        assert pub["upcoming_sessions"][0]["open_seats"] == 2
        assert pub["upcoming_sessions"][0]["confirmed_mission_name"] == "Clear the Salt Mine"
        assert pub["upcoming_sessions"][1]["confirmed_mission_name"] is None

        # Factions omit numeric standing and other campaign's factions
        assert pub["factions"] == [
            {
                "faction_name": "Lamplighters",
                "color": "#D4A853",
                "description": "Keepers of the brazier ring.",
            }
        ]
        assert "level" not in pub["factions"][0]

        # World stats strictly scoped
        assert pub["world_stats"] == {
            "active_characters": 3,  # 2 created here + 1 from admin_auth_headers fixture
            "discovered_hexes": 2,
            "completed_sessions": 1,
            "upcoming_sessions": 7,
        }

        # Zero player/character leakage in serialized payload
        raw_text = pub_res.text
        assert "PrivateHero" not in raw_text
        assert "AdminUser" not in raw_text
        assert "Secret Cult Ritual" not in raw_text
        assert "Other Syndicate" not in raw_text

        # Toggle off teasers and re-verify
        res_off = client.put(
            "/api/landing/current",
            json={
                "slug": "rattleguard",
                "is_published": True,
                "is_primary": True,
                "show_upcoming_sessions": False,
                "show_factions": False,
                "show_world_stats": False,
                "show_how_it_works": False,
            },
            headers=admin_auth_headers,
        )
        assert res_off.status_code == 200
        pub_off = client.get("/api/landing/primary").json()
        assert pub_off["upcoming_sessions"] == []
        assert pub_off["factions"] == []
        assert pub_off["world_stats"] is None
        assert pub_off["show_how_it_works"] is False


class TestHeroImageLifecycle:
    def test_upload_serve_resize_and_delete_hero_image(
        self, client, campaign, admin_auth_headers, tmp_path, monkeypatch
    ):
        storage = LocalMapLayerStorage(str(tmp_path))
        monkeypatch.setattr(landing_service, "get_layer_storage", lambda: storage)

        # Reject invalid/non-raster file
        bad_res = client.post(
            "/api/landing/current/hero-image",
            files={"file": ("evil.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
            headers=admin_auth_headers,
        )
        assert bad_res.status_code == 400

        # Reject > 5 MB file
        oversized = b"0" * (landing_service.MAX_HERO_IMAGE_BYTES + 1)
        big_res = client.post(
            "/api/landing/current/hero-image",
            files={"file": ("huge.png", oversized, "image/png")},
            headers=admin_auth_headers,
        )
        assert big_res.status_code == 413

        # Upload oversized-dimension JPEG (2400x1600) while unpublished
        wide_jpg = _make_image_bytes("JPEG", size=(2400, 1600))
        up_res = client.post(
            "/api/landing/current/hero-image",
            files={"file": ("fjord.jpg", wide_jpg, "image/jpeg")},
            headers=admin_auth_headers,
        )
        assert up_res.status_code == 200
        assert up_res.json()["has_hero_image"] is True
        assert up_res.json()["public_hero_image_url"] is None

        # Set draft slug without publishing -> public image endpoint still 404
        client.put(
            "/api/landing/current",
            json={"slug": "rattleguard", "is_published": False},
            headers=admin_auth_headers,
        )
        assert client.get("/api/landing/by-slug/rattleguard/hero-image").status_code == 404

        # Admin preview endpoint works while unpublished and returns resized dimensions
        admin_img = client.get("/api/landing/current/hero-image", headers=admin_auth_headers)
        assert admin_img.status_code == 200
        assert admin_img.headers["x-content-type-options"] == "nosniff"
        assert "no-store" in admin_img.headers["cache-control"]
        with Image.open(BytesIO(admin_img.content)) as stored_img:
            assert stored_img.width <= 1920
            assert stored_img.height <= 1080

        # Publish -> public image endpoint serves image cleanly
        pub_put = client.put(
            "/api/landing/current",
            json={"slug": "rattleguard", "is_published": True},
            headers=admin_auth_headers,
        )
        assert pub_put.status_code == 200
        hero_url = pub_put.json()["public_hero_image_url"]
        assert hero_url and hero_url.startswith("/api/landing/by-slug/rattleguard/hero-image?v=")

        pub_img = client.get(hero_url)
        assert pub_img.status_code == 200
        assert pub_img.headers["x-content-type-options"] == "nosniff"
        assert pub_img.headers["content-type"] in ("image/webp", "image/jpeg")

        # Verify file exists under tmp_path, then delete and verify cleanup
        stored_files = list(tmp_path.rglob("*"))
        assert any(p.is_file() for p in stored_files)

        del_res = client.delete("/api/landing/current/hero-image", headers=admin_auth_headers)
        assert del_res.status_code == 200
        assert del_res.json()["has_hero_image"] is False
        assert del_res.json()["public_hero_image_url"] is None
        assert not any(p.is_file() for p in tmp_path.rglob("*"))
        assert client.get("/api/landing/by-slug/rattleguard/hero-image").status_code == 404
        assert client.get("/api/landing/current/hero-image", headers=admin_auth_headers).status_code == 404


class TestLandingCardsAndMap:
    def _publish(self, client, headers, **extra):
        body = {"slug": "frontier", "is_published": True, **extra}
        res = client.put("/api/landing/current", json=body, headers=headers)
        assert res.status_code == 200, res.text
        return res.json()

    def test_cards_crud_images_and_scoping(
        self, client, db_session, campaign, admin_auth_headers, tmp_path, monkeypatch
    ):
        storage = LocalMapLayerStorage(str(tmp_path))
        monkeypatch.setattr(landing_service, "get_layer_storage", lambda: storage)
        self._publish(client, admin_auth_headers)

        res = client.post(
            "/api/landing/current/cards",
            json={"section": "people", "title": "Bramwell", "subtitle": "Quartermaster", "sort_order": 2},
            headers=admin_auth_headers,
        )
        assert res.status_code == 200, res.text
        res = client.post(
            "/api/landing/current/cards",
            json={"section": "places", "title": "Highspire", "location_name": "Highspire", "sort_order": 1},
            headers=admin_auth_headers,
        )
        cards = res.json()["cards"]
        assert [c["title"] for c in cards] == ["Highspire", "Bramwell"]
        people_id = cards[1]["id"]

        # Validation: section and title.
        assert client.post(
            "/api/landing/current/cards", json={"section": "villains", "title": "X"}, headers=admin_auth_headers
        ).status_code == 422
        assert client.post(
            "/api/landing/current/cards", json={"section": "people", "title": "  "}, headers=admin_auth_headers
        ).status_code == 422

        # location_name is dropped outside the places section.
        res = client.put(
            f"/api/landing/current/cards/{people_id}",
            json={"section": "people", "title": "Bramwell", "location_name": "Rattleguard"},
            headers=admin_auth_headers,
        )
        assert next(c for c in res.json()["cards"] if c["id"] == people_id)["location_name"] is None

        # Image upload keeps alpha, is resized and served publicly.
        crest = Image.new("RGBA", (2048, 1024), (0, 0, 0, 0))
        crest.paste((200, 30, 30, 255), (512, 256, 1536, 768))
        buf = BytesIO()
        crest.save(buf, format="PNG")
        png = buf.getvalue()
        res = client.post(
            f"/api/landing/current/cards/{people_id}/image",
            files={"file": ("p.png", png, "image/png")},
            headers=admin_auth_headers,
        )
        assert res.status_code == 200, res.text
        public = client.get("/api/landing/by-slug/frontier").json()
        url = next(c for c in public["cards"] if c["id"] == people_id)["image_url"]
        img_res = client.get(url)
        assert img_res.status_code == 200
        with Image.open(BytesIO(img_res.content)) as img:
            assert max(img.size) <= 1024
            assert "A" in img.getbands()

        # Another campaign's admin cannot touch this card.
        _, other_headers = _create_other_campaign(db_session)
        assert client.delete(f"/api/landing/current/cards/{people_id}", headers=other_headers).status_code == 404
        assert client.get(f"/api/landing/current/cards/{people_id}/image", headers=other_headers).status_code == 404

        res = client.delete(f"/api/landing/current/cards/{people_id}", headers=admin_auth_headers)
        assert [c["title"] for c in res.json()["cards"]] == ["Highspire"]
        assert client.get(url).status_code == 404
        assert not any(tmp_path.rglob("card-*"))

    def test_featured_map_pins_and_layer_validation(
        self, client, db_session, campaign, admin_auth_headers, tmp_path, monkeypatch
    ):
        storage = LocalMapLayerStorage(str(tmp_path))
        monkeypatch.setattr(landing_service, "get_layer_storage", lambda: storage)
        key = storage.put_bytes("maps/1/topo.png", _make_image_bytes("PNG"))
        hex_map = map_models.HexMap(
            campaign_id=campaign.id, name="The High Fjords", hex_size=60, topo_image_key=key,
            layer_bounds={"min_x": -500, "min_y": -400, "max_x": 500, "max_y": 400},
        )
        db_session.add(hex_map)
        db_session.commit()
        db_session.add_all([
            map_models.Hex(map_id=hex_map.id, q=0, r=1, linked_location_name="Highspire"),
            map_models.Hex(map_id=hex_map.id, q=2, r=-1, linked_location_name="Secret Ruin"),
        ])
        db_session.commit()

        admin = client.get("/api/landing/current", headers=admin_auth_headers).json()
        assert admin["available_maps"][0]["has_topo"] is True
        assert admin["available_maps"][0]["has_satellite"] is False
        assert admin["available_maps"][0]["location_names"] == ["Highspire", "Secret Ruin"]

        # Satellite isn't baked; another campaign's map id is rejected.
        res = client.put(
            "/api/landing/current",
            json={"slug": "frontier", "is_published": True, "featured_map_id": hex_map.id, "featured_map_layer": "satellite"},
            headers=admin_auth_headers,
        )
        assert res.status_code == 400
        other_camp, _ = _create_other_campaign(db_session)
        other_map = map_models.HexMap(campaign_id=other_camp.id, name="Other", topo_image_key=key)
        db_session.add(other_map)
        db_session.commit()
        res = client.put(
            "/api/landing/current",
            json={"slug": "frontier", "is_published": True, "featured_map_id": other_map.id, "featured_map_layer": "topo"},
            headers=admin_auth_headers,
        )
        assert res.status_code == 400

        self._publish(client, admin_auth_headers, featured_map_id=hex_map.id, featured_map_layer="topo")
        client.post(
            "/api/landing/current/cards",
            json={"section": "places", "title": "Highspire", "location_name": "highspire"},
            headers=admin_auth_headers,
        )

        public = client.get("/api/landing/by-slug/frontier").json()
        m = public["map"]
        assert m["name"] == "The High Fjords" and m["layer"] == "topo"
        # Only locations with a place card are pinned; the ruin stays off the public map.
        assert [p["title"] for p in m["pins"]] == ["Highspire"]
        assert m["pins"][0]["x"] == 0
        assert abs(m["pins"][0]["y"] - 60 * 3 ** 0.5) < 1e-6
        assert client.get(m["image_url"]).status_code == 200

        # Unpublishing hides the map image too.
        client.put("/api/landing/current", json={"slug": "frontier", "is_published": False}, headers=admin_auth_headers)
        assert client.get("/api/landing/by-slug/frontier/map-image").status_code == 404


    def test_build_board_projects(self, client, campaign, admin_auth_headers):
        self._publish(client, admin_auth_headers)
        post = lambda body: client.post("/api/landing/current/cards", json=body, headers=admin_auth_headers)

        # A project needs a positive gold goal; funded can't go negative.
        assert post({"section": "projects", "title": "Barracks"}).status_code == 422
        assert post({"section": "projects", "title": "Barracks", "goal_gp": 0}).status_code == 422
        assert post({"section": "projects", "title": "Barracks", "goal_gp": 500, "funded_gp": -1}).status_code == 422

        res = post({"section": "projects", "title": "Barracks", "subtitle": "Funded by Wren", "goal_gp": 500, "funded_gp": 340})
        assert res.status_code == 200, res.text
        project = next(c for c in res.json()["cards"] if c["title"] == "Barracks")
        assert (project["goal_gp"], project["funded_gp"]) == (500, 340)

        # Gold fields are dropped outside the projects section; funded defaults to 0.
        res = post({"section": "people", "title": "Bramwell", "goal_gp": 500, "funded_gp": 10})
        person = next(c for c in res.json()["cards"] if c["title"] == "Bramwell")
        assert (person["goal_gp"], person["funded_gp"]) == (None, None)
        res = post({"section": "projects", "title": "Smithy", "goal_gp": 250})
        assert next(c for c in res.json()["cards"] if c["title"] == "Smithy")["funded_gp"] == 0

        public = client.get("/api/landing/by-slug/frontier").json()
        barracks = next(c for c in public["cards"] if c["title"] == "Barracks")
        assert (barracks["section"], barracks["goal_gp"], barracks["funded_gp"], barracks["subtitle"]) == (
            "projects", 500, 340, "Funded by Wren"
        )


class TestMyCampaignLanding:
    def test_members_find_their_published_page(self, client, campaign, admin_auth_headers, player_auth_headers):
        assert client.get("/api/landing/mine").status_code == 401
        assert client.get("/api/landing/mine", headers=player_auth_headers).status_code == 404
        client.put("/api/landing/current", json={"slug": "frontier", "is_published": False}, headers=admin_auth_headers)
        assert client.get("/api/landing/mine", headers=player_auth_headers).status_code == 404
        client.put(
            "/api/landing/current",
            json={"slug": "frontier", "is_published": True, "title": "Frontier"},
            headers=admin_auth_headers,
        )
        r = client.get("/api/landing/mine", headers=player_auth_headers)
        assert r.status_code == 200
        assert r.json() == {"slug": "frontier", "title": "Frontier", "discord_invite_url": None}
