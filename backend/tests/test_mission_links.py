"""Mission prerequisites stay in the campaign; the Foundry module link is set, kept and cleared via REST."""
from app.modules.campaigns import models as campaign_models
from app.modules.missions import models as mission_models


def _mission(db_session, campaign_id, **kw):
    m = mission_models.Mission(name=kw.pop("name", "M"), campaign_id=campaign_id, **kw)
    db_session.add(m)
    db_session.commit()
    db_session.refresh(m)
    return m


def test_prerequisite_from_another_campaign_rejected(client, db_session, campaign, admin_auth_headers):
    other = campaign_models.Campaign(name="Other", discord_guild_id="other_guild_links")
    db_session.add(other)
    db_session.commit()
    foreign = _mission(db_session, other.id)
    mine = _mission(db_session, campaign.id)
    r = client.post("/api/missions/", json={"name": "X", "prerequisite_id": foreign.id}, headers=admin_auth_headers)
    assert r.status_code == 400
    r = client.put(f"/api/missions/{mine.id}", json={"name": "M", "prerequisite_id": foreign.id},
                   headers=admin_auth_headers)
    assert r.status_code == 400
    r = client.put(f"/api/missions/{mine.id}", json={"name": "M", "prerequisite_id": mine.id},
                   headers=admin_auth_headers)
    assert r.status_code == 400


def test_foundry_module_set_kept_and_cleared(client, db_session, campaign, admin_auth_headers):
    r = client.post("/api/missions/", json={"name": "Barrow", "foundry_module": "oneshot-into-the-barrow"},
                    headers=admin_auth_headers)
    assert r.status_code == 200, r.text
    mission_id = r.json()["id"]
    assert r.json()["foundry_module"] == "oneshot-into-the-barrow"
    for bad in ("../../etc", "oneshot-x\n", "Oneshot-X"):
        r = client.put(f"/api/missions/{mission_id}", json={"name": "Barrow", "foundry_module": bad},
                       headers=admin_auth_headers)
        assert r.status_code == 422, bad
    r = client.put(f"/api/missions/{mission_id}", json={"name": "Renamed"}, headers=admin_auth_headers)
    assert r.json()["foundry_module"] == "oneshot-into-the-barrow"
    r = client.put(f"/api/missions/{mission_id}", json={"name": "Renamed", "foundry_module": ""},
                   headers=admin_auth_headers)
    assert r.json()["foundry_module"] is None
