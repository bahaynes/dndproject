from datetime import datetime, timezone
from io import BytesIO
import logging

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

    if not row:
        return schemas.LandingPageAdminOut(
            campaign_id=campaign.id,
            campaign_name=campaign.name,
            current_primary_campaign_name=other_primary_name,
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
    row.updated_at = _utc_now_naive()

    db.commit()
    return build_admin_out(db, campaign_id)


def process_hero_image(raw_bytes: bytes) -> tuple[bytes, str, str]:
    """Validate, EXIF-orient, resize, and re-encode an uploaded hero banner image."""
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
            img.thumbnail((1920, 1080), Image.Resampling.LANCZOS)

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
        updated_at=row.updated_at,
    )
