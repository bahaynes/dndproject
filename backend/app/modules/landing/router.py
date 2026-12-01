from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from ...dependencies import get_current_active_admin_user, get_current_active_user, get_db
from ..auth.schemas import User
from . import schemas, service

router = APIRouter()


def _image_response(data: bytes | None, key: str, public: bool) -> Response:
    if data is None:
        raise HTTPException(status_code=404, detail="Image asset missing.")
    return Response(
        content=data,
        media_type=service.detect_hero_media_type(key),
        headers={
            "Cache-Control": "public, max-age=3600" if public else "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/primary", response_model=schemas.PublicLandingPage, tags=["Landing"])
def get_primary_landing_page(db: Session = Depends(get_db)):
    """Return the site's designated primary published campaign landing page."""
    row = service.get_primary_published(db)
    if not row:
        raise HTTPException(status_code=404, detail="No primary landing page configured.")
    return service.build_public_landing(db, row)


@router.get("/by-slug/{slug}", response_model=schemas.PublicLandingPage, tags=["Landing"])
def get_landing_page_by_slug(slug: str, db: Session = Depends(get_db)):
    """Return a published campaign landing page by its public URL slug."""
    row = service.get_published_by_slug(db, slug)
    if not row:
        raise HTTPException(status_code=404, detail="Landing page not found.")
    return service.build_public_landing(db, row)


@router.get("/by-slug/{slug}/hero-image", tags=["Landing"])
def get_public_hero_image(slug: str, db: Session = Depends(get_db)):
    """Serve the hero banner image for a published campaign landing page."""
    row = service.get_published_by_slug(db, slug)
    if not row or not row.hero_image_key:
        raise HTTPException(status_code=404, detail="Hero image not found.")

    data = service.get_layer_storage().get_bytes(row.hero_image_key)
    if data is None:
        raise HTTPException(status_code=404, detail="Hero image asset missing.")

    return Response(
        content=data,
        media_type=service.detect_hero_media_type(row.hero_image_key),
        headers={
            "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/mine", tags=["Landing"])
def get_my_campaign_landing(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """The published landing page slug of the signed-in member's campaign, so players can find it again."""
    row = service.get_landing_by_campaign_id(db, current_user.campaign_id)
    if not row or not row.is_published or not row.slug:
        raise HTTPException(status_code=404, detail="This campaign has no published landing page.")
    return {
        "slug": row.slug,
        "title": row.title or (row.campaign.name if row.campaign else row.slug),
        "discord_invite_url": row.discord_invite_url,
    }


@router.get("/current", response_model=schemas.LandingPageAdminOut, tags=["Admin"])
def get_current_landing_page(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    """Return the active campaign's landing page configuration for DM editing."""
    return service.build_admin_out(db, current_user.campaign_id)


@router.put("/current", response_model=schemas.LandingPageAdminOut, tags=["Admin"])
def update_current_landing_page(
    payload: schemas.LandingPageUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    """Create or update the active campaign's landing page settings."""
    return service.upsert_landing(db, current_user.campaign_id, payload)


@router.post("/current/hero-image", response_model=schemas.LandingPageAdminOut, tags=["Admin"])
async def upload_current_hero_image(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    """Upload, validate, and optimize a hero banner image for the active campaign."""
    raw_bytes = await file.read(service.MAX_HERO_IMAGE_BYTES + 1)
    return service.save_hero_image(db, current_user.campaign_id, raw_bytes)


@router.delete("/current/hero-image", response_model=schemas.LandingPageAdminOut, tags=["Admin"])
def remove_current_hero_image(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    """Remove the hero banner image from the active campaign's landing page."""
    return service.delete_hero_image(db, current_user.campaign_id)


@router.get("/current/hero-image", tags=["Admin"])
def get_current_hero_image(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    """Serve the active campaign's hero banner image for DM preview even while unpublished."""
    row = service.get_landing_by_campaign_id(db, current_user.campaign_id)
    if not row or not row.hero_image_key:
        raise HTTPException(status_code=404, detail="Hero image not found.")

    data = service.get_layer_storage().get_bytes(row.hero_image_key)
    if data is None:
        raise HTTPException(status_code=404, detail="Hero image asset missing.")

    return Response(
        content=data,
        media_type=service.detect_hero_media_type(row.hero_image_key),
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/by-slug/{slug}/cards/{card_id}/image", tags=["Landing"])
def get_public_card_image(slug: str, card_id: int, db: Session = Depends(get_db)):
    """Serve a card image (portrait, crest, gallery shot) for a published landing page."""
    row = service.get_published_by_slug(db, slug)
    card = service.get_card(db, row.campaign_id, card_id) if row else None
    if not card or not card.image_key:
        raise HTTPException(status_code=404, detail="Image not found.")
    return _image_response(service.get_layer_storage().get_bytes(card.image_key), card.image_key, True)


@router.get("/by-slug/{slug}/map-image", tags=["Landing"])
def get_public_map_image(slug: str, db: Session = Depends(get_db)):
    """Serve the featured map layer of a published landing page."""
    row = service.get_published_by_slug(db, slug)
    found = service.get_featured_map_image(row, db) if row else None
    if not found:
        raise HTTPException(status_code=404, detail="Map image not found.")
    data, key = found
    return Response(
        content=data,
        media_type="image/png" if key.lower().endswith(".png") else service.detect_hero_media_type(key),
        headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/current/cards", response_model=schemas.LandingPageAdminOut, tags=["Admin"])
def create_card(
    payload: schemas.LandingCardIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    return service.create_card(db, current_user.campaign_id, payload)


@router.put("/current/cards/{card_id}", response_model=schemas.LandingPageAdminOut, tags=["Admin"])
def update_card(
    card_id: int,
    payload: schemas.LandingCardIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    return service.update_card(db, current_user.campaign_id, card_id, payload)


@router.delete("/current/cards/{card_id}", response_model=schemas.LandingPageAdminOut, tags=["Admin"])
def delete_card(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    return service.delete_card(db, current_user.campaign_id, card_id)


@router.post(
    "/current/cards/{card_id}/image", response_model=schemas.LandingPageAdminOut, tags=["Admin"]
)
async def upload_card_image(
    card_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    raw_bytes = await file.read(service.MAX_HERO_IMAGE_BYTES + 1)
    return service.save_card_image(db, current_user.campaign_id, card_id, raw_bytes)


@router.delete(
    "/current/cards/{card_id}/image", response_model=schemas.LandingPageAdminOut, tags=["Admin"]
)
def remove_card_image(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    return service.delete_card_image(db, current_user.campaign_id, card_id)


@router.get("/current/cards/{card_id}/image", tags=["Admin"])
def get_current_card_image(
    card_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_admin_user),
):
    """Serve a card image for DM preview, even while unpublished."""
    card = service.get_card(db, current_user.campaign_id, card_id)
    if not card or not card.image_key:
        raise HTTPException(status_code=404, detail="Image not found.")
    return _image_response(service.get_layer_storage().get_bytes(card.image_key), card.image_key, False)
