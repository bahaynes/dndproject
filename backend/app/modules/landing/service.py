from datetime import datetime, timezone
from io import BytesIO
import hashlib
import logging
import math

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError, features
from sqlalchemy.orm import Session, joinedload, selectinload

from ..campaigns import models as campaign_models
from ..characters import models as char_models
from ..factions import models as faction_models
from ..maps import models as map_models
from ..maps.storage import get_layer_storage
from ..sessions import models as session_models
from . import models, schemas

logger = logging.getLogger(__name__)

MAX_HERO_IMAGE_BYTES = 5 * 1024 * 1024
HERO_MAX_SIZE = (1920, 1080)
CARD_MAX_SIZE = (1024, 1024)
_SQRT3 = math.sqrt(3)
_UPCOMING_SESSION_STATUSES = ("Scheduled", "Open", "Contested", "Confirmed")
_ALLOWED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hero_cache_version(updated_at: datetime | None) -> int:
    if not updated_at:
        return 0
    ts = updated_at.replace(tzinfo=timezone.utc) if updated_at.tzinfo is None else updated_at
    return int(ts.timestamp())


def _public_hero_url(row: models.CampaignLandingPage) -> str | None:
    if not row.is_published or not row.slug or not row.hero_image_key:
        return None
    version = _hero_cache_version(row.updated_at)
    return f"/api/landing/by-slug/{row.slug}/hero-image?v={version}"


def detect_hero_media_type(key: str) -> str:
    lower = key.lower()
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".png"):
        return "image/png"
    return "image/jpeg"


def get_landing_by_campaign_id(
    db: Session, campaign_id: int
) -> models.CampaignLandingPage | None:
    return (
        db.query(models.CampaignLandingPage)
        .filter(models.CampaignLandingPage.campaign_id == campaign_id)
        .first()
    )


def get_published_by_slug(db: Session, slug: str) -> models.CampaignLandingPage | None:
    cleaned = slug.strip().lower()
    if not cleaned:
        return None
    return (
        db.query(models.CampaignLandingPage)
        .options(joinedload(models.CampaignLandingPage.campaign))
        .filter(
            models.CampaignLandingPage.slug == cleaned,
            models.CampaignLandingPage.is_published.is_(True),
        )
        .first()
    )


def get_primary_published(db: Session) -> models.CampaignLandingPage | None:
    return (
        db.query(models.CampaignLandingPage)
        .options(joinedload(models.CampaignLandingPage.campaign))
        .filter(
            models.CampaignLandingPage.is_published.is_(True),
            models.CampaignLandingPage.is_primary.is_(True),
        )
        .first()
    )


def _get_other_primary_campaign_name(db: Session, campaign_id: int) -> str | None:
    other = (
        db.query(models.CampaignLandingPage)
        .options(joinedload(models.CampaignLandingPage.campaign))
        .filter(
            models.CampaignLandingPage.campaign_id != campaign_id,
            models.CampaignLandingPage.is_published.is_(True),
            models.CampaignLandingPage.is_primary.is_(True),
        )
        .first()
    )
    if other and other.campaign:
        return other.campaign.name
    return None


def build_admin_out(db: Session, campaign_id: int) -> schemas.LandingPageAdminOut:
    campaign = (
        db.query(campaign_models.Campaign)
        .filter(campaign_models.Campaign.id == campaign_id)
        .first()
    )
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    row = get_landing_by_campaign_id(db, campaign_id)
    other_primary_name = _get_other_primary_campaign_name(db, campaign_id)
    available_maps = _map_options(db, campaign_id)
    cards = [_card_admin_out(c) for c in list_cards(db, campaign_id)]

    if not row:
        return schemas.LandingPageAdminOut(
            campaign_id=campaign.id,
            campaign_name=campaign.name,
            current_primary_campaign_name=other_primary_name,
            available_maps=available_maps,
            cards=cards,
        )

    return schemas.LandingPageAdminOut(
        campaign_id=campaign.id,
        campaign_name=campaign.name,
        slug=row.slug,
        is_published=bool(row.is_published),
        is_primary=bool(row.is_primary),
        title=row.title,
        tagline=row.tagline,
        has_hero_image=bool(row.hero_image_key),
        public_hero_image_url=_public_hero_url(row),
        hero_image_alt=row.hero_image_alt,
        body_markdown=row.body_markdown,
        discord_invite_url=row.discord_invite_url,
        show_upcoming_sessions=bool(row.show_upcoming_sessions),
        show_factions=bool(row.show_factions),
        show_world_stats=bool(row.show_world_stats),
        show_how_it_works=bool(row.show_how_it_works),
        current_primary_campaign_name=other_primary_name,
        featured_map_id=row.featured_map_id,
        featured_map_layer=row.featured_map_layer,
        available_maps=available_maps,
        cards=cards,
        updated_at=row.updated_at,
    )


def upsert_landing(
    db: Session, campaign_id: int, payload: schemas.LandingPageUpdate
) -> schemas.LandingPageAdminOut:
    if payload.is_published and not payload.slug:
        raise HTTPException(
            status_code=400, detail="A URL slug is required before publishing."
        )
    if payload.is_primary and not payload.is_published:
        raise HTTPException(
            status_code=400,
            detail="Publish the landing page before setting it as the site homepage.",
        )

    if payload.slug:
        conflict = (
            db.query(models.CampaignLandingPage)
            .filter(
                models.CampaignLandingPage.slug == payload.slug,
                models.CampaignLandingPage.campaign_id != campaign_id,
            )
            .first()
        )
        if conflict:
            raise HTTPException(
                status_code=409,
                detail="That URL slug is already in use by another campaign.",
            )

    if payload.featured_map_id is not None:
        db_map = _campaign_map(db, campaign_id, payload.featured_map_id)
        if not db_map:
            raise HTTPException(status_code=400, detail="Featured map not found in this campaign.")
        if not payload.featured_map_layer or not _layer_key(db_map, payload.featured_map_layer):
            raise HTTPException(
                status_code=400,
                detail="Pick a baked layer (topo or satellite) for the featured map.",
            )

    if payload.is_primary:
        (
            db.query(models.CampaignLandingPage)
            .filter(
                models.CampaignLandingPage.campaign_id != campaign_id,
                models.CampaignLandingPage.is_primary.is_(True),
            )
            .update({models.CampaignLandingPage.is_primary: False}, synchronize_session=False)
        )

    row = get_landing_by_campaign_id(db, campaign_id)
    if not row:
        row = models.CampaignLandingPage(campaign_id=campaign_id)
        db.add(row)

    row.slug = payload.slug
    row.is_published = payload.is_published
    row.is_primary = payload.is_primary
    row.title = payload.title
    row.tagline = payload.tagline
    row.hero_image_alt = payload.hero_image_alt
    row.body_markdown = payload.body_markdown
    row.discord_invite_url = payload.discord_invite_url
    row.show_upcoming_sessions = payload.show_upcoming_sessions
    row.show_factions = payload.show_factions
    row.show_world_stats = payload.show_world_stats
    row.show_how_it_works = payload.show_how_it_works
    row.featured_map_id = payload.featured_map_id
    row.featured_map_layer = payload.featured_map_layer if payload.featured_map_id else None
    row.updated_at = _utc_now_naive()

    db.commit()
    return build_admin_out(db, campaign_id)


def process_hero_image(
    raw_bytes: bytes, max_size: tuple[int, int] = HERO_MAX_SIZE
) -> tuple[bytes, str, str]:
    """Validate, EXIF-orient, resize, and re-encode an uploaded landing image (alpha kept for WebP)."""
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    if len(raw_bytes) > MAX_HERO_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 5 MB limit.")

    try:
        with Image.open(BytesIO(raw_bytes)) as opened:
            img_format = opened.format
            if img_format not in _ALLOWED_IMAGE_FORMATS:
                raise HTTPException(
                    status_code=400,
                    detail="Only PNG, JPEG, and WebP images are supported.",
                )
            img = ImageOps.exif_transpose(opened)
            img.thumbnail(max_size, Image.Resampling.LANCZOS)

            has_alpha = img.mode in ("RGBA", "LA", "PA") or (
                img.mode == "P" and "transparency" in img.info
            )
            out = BytesIO()
            if features.check("webp"):
                target_mode = "RGBA" if has_alpha else "RGB"
                if img.mode != target_mode:
                    img = img.convert(target_mode)
                img.save(out, format="WEBP", quality=85, method=4)
                return out.getvalue(), "webp", "image/webp"

            if has_alpha:
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (17, 19, 24))
                bg.paste(rgba, mask=rgba.getchannel("A"))
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")
            img.save(out, format="JPEG", quality=88, optimize=True)
            return out.getvalue(), "jpg", "image/jpeg"
    except HTTPException:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise HTTPException(status_code=400, detail="Invalid image file.") from exc


def save_hero_image(
    db: Session, campaign_id: int, raw_bytes: bytes
) -> schemas.LandingPageAdminOut:
    encoded, ext, mime = process_hero_image(raw_bytes)

    row = get_landing_by_campaign_id(db, campaign_id)
    if not row:
        row = models.CampaignLandingPage(campaign_id=campaign_id)
        db.add(row)
        db.flush()

    old_key = row.hero_image_key
    storage = get_layer_storage()
    stored_key = storage.put_bytes(
        f"campaigns/{campaign_id}/landing/hero.{ext}",
        encoded,
        content_type=mime,
    )

    if old_key and old_key != stored_key:
        try:
            storage.delete_bytes(old_key)
        except Exception:
            logger.warning("Failed to remove previous hero image key %s", old_key, exc_info=True)

    row.hero_image_key = stored_key
    row.updated_at = _utc_now_naive()
    db.commit()
    return build_admin_out(db, campaign_id)


def delete_hero_image(db: Session, campaign_id: int) -> schemas.LandingPageAdminOut:
    row = get_landing_by_campaign_id(db, campaign_id)
    if row and row.hero_image_key:
        old_key = row.hero_image_key
        try:
            get_layer_storage().delete_bytes(old_key)
        except Exception:
            logger.warning("Failed to delete hero image key %s", old_key, exc_info=True)
        row.hero_image_key = None
        row.updated_at = _utc_now_naive()
        db.commit()
    return build_admin_out(db, campaign_id)


def build_public_landing(
    db: Session, row: models.CampaignLandingPage
) -> schemas.PublicLandingPage:
    now = _utc_now_naive()
    campaign_name = row.campaign.name if row.campaign else "West Marches"
    title = row.title or campaign_name

    upcoming_sessions: list[schemas.PublicSessionTeaser] = []
    if row.show_upcoming_sessions:
        sessions = (
            db.query(session_models.GameSession)
            .options(
                selectinload(session_models.GameSession.players),
                joinedload(session_models.GameSession.confirmed_mission),
            )
            .filter(
                session_models.GameSession.campaign_id == row.campaign_id,
                session_models.GameSession.status.in_(_UPCOMING_SESSION_STATUSES),
                session_models.GameSession.session_date >= now,
            )
            .order_by(session_models.GameSession.session_date.asc())
            .limit(6)
            .all()
        )
        for s in sessions:
            seats_taken = len(s.players)
            max_players = s.max_players or 6
            mission = s.confirmed_mission
            confirmed_mission_name = (
                mission.name
                if (mission and mission.is_discoverable and mission.status != "Hidden")
                else None
            )
            upcoming_sessions.append(
                schemas.PublicSessionTeaser(
                    id=s.id,
                    name=s.name,
                    session_date=s.session_date,
                    status=s.status,
                    seats_taken=seats_taken,
                    max_players=max_players,
                    open_seats=max(0, max_players - seats_taken),
                    confirmed_mission_name=confirmed_mission_name,
                )
            )

    factions: list[schemas.PublicFactionTeaser] = []
    if row.show_factions:
        faction_rows = (
            db.query(faction_models.FactionReputation)
            .filter(faction_models.FactionReputation.campaign_id == row.campaign_id)
            .order_by(faction_models.FactionReputation.id.asc())
            .all()
        )
        factions = [
            schemas.PublicFactionTeaser(
                faction_name=f.faction_name,
                color=f.color,
                description=f.description,
            )
            for f in faction_rows
        ]

    world_stats: schemas.PublicWorldStats | None = None
    if row.show_world_stats:
        active_characters = (
            db.query(char_models.Character)
            .filter(
                char_models.Character.campaign_id == row.campaign_id,
                char_models.Character.status == "Active",
            )
            .count()
        )
        discovered_hexes = (
            db.query(map_models.Hex)
            .join(map_models.HexMap, map_models.Hex.map_id == map_models.HexMap.id)
            .filter(
                map_models.HexMap.campaign_id == row.campaign_id,
                map_models.Hex.is_discovered.is_(True),
            )
            .count()
        )
        completed_sessions = (
            db.query(session_models.GameSession)
            .filter(
                session_models.GameSession.campaign_id == row.campaign_id,
                session_models.GameSession.status == "Completed",
            )
            .count()
        )
        upcoming_count = (
            db.query(session_models.GameSession)
            .filter(
                session_models.GameSession.campaign_id == row.campaign_id,
                session_models.GameSession.status.in_(_UPCOMING_SESSION_STATUSES),
                session_models.GameSession.session_date >= now,
            )
            .count()
        )
        world_stats = schemas.PublicWorldStats(
            active_characters=active_characters,
            discovered_hexes=discovered_hexes,
            completed_sessions=completed_sessions,
            upcoming_sessions=upcoming_count,
        )

    cards = list_cards(db, row.campaign_id)

    return schemas.PublicLandingPage(
        slug=row.slug or "",
        campaign_name=campaign_name,
        title=title,
        tagline=row.tagline,
        hero_image_url=_public_hero_url(row),
        hero_image_alt=row.hero_image_alt,
        body_markdown=row.body_markdown,
        discord_invite_url=row.discord_invite_url,
        show_upcoming_sessions=bool(row.show_upcoming_sessions),
        show_factions=bool(row.show_factions),
        show_world_stats=bool(row.show_world_stats),
        show_how_it_works=bool(row.show_how_it_works),
        upcoming_sessions=upcoming_sessions,
        factions=factions,
        world_stats=world_stats,
        cards=[_public_card(row, c) for c in cards],
        map=_public_map(db, row, cards),
        updated_at=row.updated_at,
    )


# --- Featured map -----------------------------------------------------------


def _campaign_map(db: Session, campaign_id: int, map_id: int) -> map_models.HexMap | None:
    return (
        db.query(map_models.HexMap)
        .filter(map_models.HexMap.id == map_id, map_models.HexMap.campaign_id == campaign_id)
        .first()
    )


def _layer_key(db_map: map_models.HexMap, layer: str | None) -> str | None:
    if layer == "topo":
        return db_map.topo_image_key
    if layer == "satellite":
        return db_map.satellite_image_key
    return None


def _map_options(db: Session, campaign_id: int) -> list[schemas.LandingMapOption]:
    maps = (
        db.query(map_models.HexMap)
        .filter(map_models.HexMap.campaign_id == campaign_id)
        .order_by(map_models.HexMap.id.asc())
        .all()
    )
    options = []
    for m in maps:
        names = sorted(
            {
                name
                for (name,) in db.query(map_models.Hex.linked_location_name)
                .filter(map_models.Hex.map_id == m.id, map_models.Hex.linked_location_name.isnot(None))
                .all()
                if name
            }
        )
        options.append(
            schemas.LandingMapOption(
                id=m.id,
                name=m.name,
                has_topo=bool(m.topo_image_key),
                has_satellite=bool(m.satellite_image_key),
                location_names=names,
            )
        )
    return options


def get_featured_map_image(row: models.CampaignLandingPage, db: Session) -> tuple[bytes, str] | None:
    """Return (bytes, key) of the published page's featured map layer, or None."""
    if not row.featured_map_id:
        return None
    db_map = _campaign_map(db, row.campaign_id, row.featured_map_id)
    key = _layer_key(db_map, row.featured_map_layer) if db_map else None
    if not key:
        return None
    data = get_layer_storage().get_bytes(key)
    return (data, key) if data is not None else None


def _hex_center(q: int, r: int, size: float) -> tuple[float, float]:
    # Same flat-top axial layout as frontend/src/lib/utils/hexMath.ts hexToPixel.
    return size * 1.5 * q, size * (_SQRT3 / 2 * q + _SQRT3 * r)


def _public_map(
    db: Session, row: models.CampaignLandingPage, cards: list[models.CampaignLandingCard]
) -> schemas.PublicLandingMap | None:
    if not row.featured_map_id or not row.slug:
        return None
    db_map = _campaign_map(db, row.campaign_id, row.featured_map_id)
    if not db_map or not db_map.layer_bounds or not _layer_key(db_map, row.featured_map_layer):
        return None

    hex_size = db_map.hex_size or 60
    wanted = {
        c.location_name.strip().lower(): c
        for c in cards
        if c.section == "places" and c.location_name
    }
    pins: list[schemas.PublicMapPin] = []
    if wanted:
        hexes = (
            db.query(map_models.Hex)
            .filter(map_models.Hex.map_id == db_map.id, map_models.Hex.linked_location_name.isnot(None))
            .all()
        )
        seen: set[int] = set()
        for h in hexes:
            card = wanted.get((h.linked_location_name or "").strip().lower())
            if not card or card.id in seen:
                continue
            seen.add(card.id)
            x, y = _hex_center(h.q, h.r, hex_size)
            pins.append(
                schemas.PublicMapPin(
                    card_id=card.id, title=card.title, x=x, y=y, image_url=_public_card_image_url(row, card)
                )
            )

    key = _layer_key(db_map, row.featured_map_layer) or ""
    version = hashlib.sha1(key.encode()).hexdigest()[:8]
    return schemas.PublicLandingMap(
        name=db_map.name,
        layer=row.featured_map_layer,
        image_url=f"/api/landing/by-slug/{row.slug}/map-image?v={version}",
        bounds={k: float(v) for k, v in db_map.layer_bounds.items()},
        hex_size=hex_size,
        pins=pins,
    )


# --- Cards ------------------------------------------------------------------


def list_cards(db: Session, campaign_id: int) -> list[models.CampaignLandingCard]:
    return (
        db.query(models.CampaignLandingCard)
        .filter(models.CampaignLandingCard.campaign_id == campaign_id)
        .order_by(models.CampaignLandingCard.sort_order.asc(), models.CampaignLandingCard.id.asc())
        .all()
    )


def get_card(db: Session, campaign_id: int, card_id: int) -> models.CampaignLandingCard | None:
    return (
        db.query(models.CampaignLandingCard)
        .filter(
            models.CampaignLandingCard.id == card_id,
            models.CampaignLandingCard.campaign_id == campaign_id,
        )
        .first()
    )


def _require_card(db: Session, campaign_id: int, card_id: int) -> models.CampaignLandingCard:
    card = get_card(db, campaign_id, card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found.")
    return card


def _card_admin_out(card: models.CampaignLandingCard) -> schemas.LandingCardAdminOut:
    return schemas.LandingCardAdminOut(
        id=card.id,
        section=card.section,
        title=card.title,
        subtitle=card.subtitle,
        body=card.body,
        has_image=bool(card.image_key),
        image_alt=card.image_alt,
        location_name=card.location_name,
        sort_order=card.sort_order or 0,
        goal_gp=card.goal_gp,
        funded_gp=card.funded_gp,
        updated_at=card.updated_at,
    )


def _public_card_image_url(
    row: models.CampaignLandingPage, card: models.CampaignLandingCard
) -> str | None:
    if not row.slug or not card.image_key:
        return None
    return f"/api/landing/by-slug/{row.slug}/cards/{card.id}/image?v={_hero_cache_version(card.updated_at)}"


def _public_card(
    row: models.CampaignLandingPage, card: models.CampaignLandingCard
) -> schemas.PublicLandingCard:
    return schemas.PublicLandingCard(
        id=card.id,
        section=card.section,
        title=card.title,
        subtitle=card.subtitle,
        body=card.body,
        image_url=_public_card_image_url(row, card),
        image_alt=card.image_alt,
        goal_gp=card.goal_gp,
        funded_gp=card.funded_gp,
    )


def _apply_card(card: models.CampaignLandingCard, payload: schemas.LandingCardIn) -> None:
    card.section = payload.section
    card.title = payload.title
    card.subtitle = payload.subtitle
    card.body = payload.body
    card.image_alt = payload.image_alt
    card.location_name = payload.location_name if payload.section == "places" else None
    card.sort_order = payload.sort_order
    is_project = payload.section == "projects"
    card.goal_gp = payload.goal_gp if is_project else None
    card.funded_gp = (payload.funded_gp or 0) if is_project else None
    card.updated_at = _utc_now_naive()


def create_card(
    db: Session, campaign_id: int, payload: schemas.LandingCardIn
) -> schemas.LandingPageAdminOut:
    card = models.CampaignLandingCard(campaign_id=campaign_id)
    _apply_card(card, payload)
    db.add(card)
    db.commit()
    return build_admin_out(db, campaign_id)


def update_card(
    db: Session, campaign_id: int, card_id: int, payload: schemas.LandingCardIn
) -> schemas.LandingPageAdminOut:
    card = _require_card(db, campaign_id, card_id)
    _apply_card(card, payload)
    db.commit()
    return build_admin_out(db, campaign_id)


def _delete_stored(key: str | None) -> None:
    if not key:
        return
    try:
        get_layer_storage().delete_bytes(key)
    except Exception:
        logger.warning("Failed to delete landing image key %s", key, exc_info=True)


def delete_card(db: Session, campaign_id: int, card_id: int) -> schemas.LandingPageAdminOut:
    card = _require_card(db, campaign_id, card_id)
    _delete_stored(card.image_key)
    db.delete(card)
    db.commit()
    return build_admin_out(db, campaign_id)


def save_card_image(
    db: Session, campaign_id: int, card_id: int, raw_bytes: bytes
) -> schemas.LandingPageAdminOut:
    card = _require_card(db, campaign_id, card_id)
    encoded, ext, mime = process_hero_image(raw_bytes, CARD_MAX_SIZE)
    old_key = card.image_key
    stored_key = get_layer_storage().put_bytes(
        f"campaigns/{campaign_id}/landing/card-{card.id}.{ext}", encoded, content_type=mime
    )
    if old_key and old_key != stored_key:
        _delete_stored(old_key)
    card.image_key = stored_key
    card.updated_at = _utc_now_naive()
    db.commit()
    return build_admin_out(db, campaign_id)


def delete_card_image(db: Session, campaign_id: int, card_id: int) -> schemas.LandingPageAdminOut:
    card = _require_card(db, campaign_id, card_id)
    if card.image_key:
        _delete_stored(card.image_key)
        card.image_key = None
        card.updated_at = _utc_now_naive()
        db.commit()
    return build_admin_out(db, campaign_id)
