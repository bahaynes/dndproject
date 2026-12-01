from datetime import datetime
import re
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_RESERVED_SLUGS = {
    "login",
    "dashboard",
    "admin",
    "campaigns",
    "api",
    "docs",
    "privacy",
    "terms",
    "c",
    "new",
    "edit",
    "primary",
    "current",
    "by-slug",
    "sessions",
    "missions",
    "maps",
    "town",
    "characters",
    "roster",
    "store",
    "factions",
    "ledger",
}
_DISCORD_INVITE_RE = re.compile(
    r"^https://(?:discord\.gg|discord\.com/invite)/[A-Za-z0-9-]+/?$"
)


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _clean_optional_single_line(value: Optional[str], field_label: str, max_len: int) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if _has_control_chars(stripped):
        raise ValueError(f"{field_label} cannot contain control characters or newlines.")
    if len(stripped) > max_len:
        raise ValueError(f"{field_label} cannot exceed {max_len} characters.")
    return stripped


class LandingPageUpdate(BaseModel):
    """Admin payload for creating or updating a campaign's public landing page."""

    slug: Optional[str] = None
    is_published: bool = False
    is_primary: bool = False
    title: Optional[str] = None
    tagline: Optional[str] = None
    hero_image_alt: Optional[str] = None
    body_markdown: Optional[str] = None
    discord_invite_url: Optional[str] = None
    show_upcoming_sessions: bool = True
    show_factions: bool = True
    show_world_stats: bool = True
    show_how_it_works: bool = True

    @field_validator("slug", mode="before")
    @classmethod
    def _validate_slug(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Slug must be a string.")
        cleaned = v.strip().lower()
        if not cleaned:
            return None
        if len(cleaned) < 2 or len(cleaned) > 64:
            raise ValueError("Slug must be between 2 and 64 characters.")
        if not _SLUG_RE.fullmatch(cleaned):
            raise ValueError(
                "Slug may only contain lowercase letters, numbers, and single hyphens."
            )
        if cleaned in _RESERVED_SLUGS:
            raise ValueError(f"Slug '{cleaned}' is reserved.")
        return cleaned

    @field_validator("title", mode="before")
    @classmethod
    def _validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not isinstance(v, str):
            raise ValueError("Title must be a string.")
        return _clean_optional_single_line(v, "Title", 120)

    @field_validator("tagline", mode="before")
    @classmethod
    def _validate_tagline(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not isinstance(v, str):
            raise ValueError("Tagline must be a string.")
        return _clean_optional_single_line(v, "Tagline", 280)

    @field_validator("hero_image_alt", mode="before")
    @classmethod
    def _validate_hero_alt(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not isinstance(v, str):
            raise ValueError("Hero image alt text must be a string.")
        return _clean_optional_single_line(v, "Hero image alt text", 200)

    @field_validator("body_markdown", mode="before")
    @classmethod
    def _validate_body_markdown(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Campaign primer must be a string.")
        stripped = v.strip()
        if not stripped:
            return None
        if "\x00" in stripped:
            raise ValueError("Campaign primer cannot contain null bytes.")
        if len(stripped) > 50000:
            raise ValueError("Campaign primer cannot exceed 50,000 characters.")
        return stripped

    @field_validator("discord_invite_url", mode="before")
    @classmethod
    def _validate_discord_invite(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Discord invite URL must be a string.")
        cleaned = _clean_optional_single_line(v, "Discord invite URL", 255)
        if cleaned is None:
            return None
        if not _DISCORD_INVITE_RE.fullmatch(cleaned):
            raise ValueError(
                "Discord invite URL must start with https://discord.gg/ or https://discord.com/invite/."
            )
        return cleaned


class LandingPageAdminOut(BaseModel):
    """Full landing page configuration returned to campaign admins."""

    model_config = ConfigDict(from_attributes=True)

    campaign_id: int
    campaign_name: str
    slug: Optional[str] = None
    is_published: bool = False
    is_primary: bool = False
    title: Optional[str] = None
    tagline: Optional[str] = None
    has_hero_image: bool = False
    public_hero_image_url: Optional[str] = None
    hero_image_alt: Optional[str] = None
    body_markdown: Optional[str] = None
    discord_invite_url: Optional[str] = None
    show_upcoming_sessions: bool = True
    show_factions: bool = True
    show_world_stats: bool = True
    show_how_it_works: bool = True
    current_primary_campaign_name: Optional[str] = None
    updated_at: Optional[datetime] = None


class PublicSessionTeaser(BaseModel):
    """Sanitized upcoming session card for unauthenticated landing pages."""

    id: int
    name: str
    session_date: datetime
    status: str
    seats_taken: int
    max_players: int
    open_seats: int
    confirmed_mission_name: Optional[str] = None


class PublicFactionTeaser(BaseModel):
    """Sanitized faction overview without internal standing scores or logs."""

    faction_name: str
    color: Optional[str] = None
    description: Optional[str] = None


class PublicWorldStats(BaseModel):
    """Aggregate public campaign activity metrics."""

    active_characters: int
    discovered_hexes: int
    completed_sessions: int
    upcoming_sessions: int


class PublicLandingPage(BaseModel):
    """Publicly readable payload for a published campaign landing page."""

    slug: str
    campaign_name: str
    title: str
    tagline: Optional[str] = None
    hero_image_url: Optional[str] = None
    hero_image_alt: Optional[str] = None
    body_markdown: Optional[str] = None
    discord_invite_url: Optional[str] = None
    show_upcoming_sessions: bool = True
    show_factions: bool = True
    show_world_stats: bool = True
    show_how_it_works: bool = True
    upcoming_sessions: list[PublicSessionTeaser] = Field(default_factory=list)
    factions: list[PublicFactionTeaser] = Field(default_factory=list)
    world_stats: Optional[PublicWorldStats] = None
    updated_at: datetime
