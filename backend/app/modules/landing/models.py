from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from ...database import Base


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CampaignLandingPage(Base):
    """DM-configurable public landing page settings for a campaign."""

    __tablename__ = "campaign_landing_pages"

    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(
        Integer, ForeignKey("campaigns.id"), nullable=False, unique=True, index=True
    )
    slug = Column(String(80), nullable=True, unique=True, index=True)
    is_published = Column(
        Boolean, nullable=False, default=False, server_default=sa.false()
    )
    is_primary = Column(
        Boolean, nullable=False, default=False, server_default=sa.false()
    )

    title = Column(String(120), nullable=True)
    tagline = Column(String(280), nullable=True)
    hero_image_key = Column(String(255), nullable=True)
    hero_image_alt = Column(String(200), nullable=True)
    body_markdown = Column(Text, nullable=True)
    discord_invite_url = Column(String(255), nullable=True)

    show_upcoming_sessions = Column(
        Boolean, nullable=False, default=True, server_default=sa.true()
    )
    show_factions = Column(
        Boolean, nullable=False, default=True, server_default=sa.true()
    )
    show_world_stats = Column(
        Boolean, nullable=False, default=True, server_default=sa.true()
    )
    show_how_it_works = Column(
        Boolean, nullable=False, default=True, server_default=sa.true()
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=_utc_now_naive,
    )

    campaign = relationship("Campaign")
