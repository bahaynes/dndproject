"""Add campaign_landing_pages table

Revision ID: 0012_add_campaign_landing_pages
Revises: 0011_add_mcp_oauth
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0012_add_campaign_landing_pages'
down_revision: Union[str, None] = '0011_add_mcp_oauth'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'campaign_landing_pages',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('campaign_id', sa.Integer(), sa.ForeignKey('campaigns.id'), nullable=False),
        sa.Column('slug', sa.String(length=80), nullable=True),
        sa.Column('is_published', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('title', sa.String(length=120), nullable=True),
        sa.Column('tagline', sa.String(length=280), nullable=True),
        sa.Column('hero_image_key', sa.String(length=255), nullable=True),
        sa.Column('hero_image_alt', sa.String(length=200), nullable=True),
        sa.Column('body_markdown', sa.Text(), nullable=True),
        sa.Column('discord_invite_url', sa.String(length=255), nullable=True),
        sa.Column('show_upcoming_sessions', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('show_factions', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('show_world_stats', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('show_how_it_works', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_campaign_landing_pages_id', 'campaign_landing_pages', ['id'])
    op.create_index(
        'ix_campaign_landing_pages_campaign_id',
        'campaign_landing_pages',
        ['campaign_id'],
        unique=True,
    )
    op.create_index(
        'ix_campaign_landing_pages_slug',
        'campaign_landing_pages',
        ['slug'],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index('ix_campaign_landing_pages_slug', table_name='campaign_landing_pages')
    op.drop_index('ix_campaign_landing_pages_campaign_id', table_name='campaign_landing_pages')
    op.drop_index('ix_campaign_landing_pages_id', table_name='campaign_landing_pages')
    op.drop_table('campaign_landing_pages')
