"""Add landing page cards and featured map

Revision ID: 0013_landing_cards_and_map
Revises: 0012_add_campaign_landing_pages
Create Date: 2026-12-01 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0013_landing_cards_and_map'
down_revision: Union[str, None] = '0012_add_campaign_landing_pages'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('campaign_landing_pages') as batch:
        batch.add_column(
            sa.Column(
                'featured_map_id',
                sa.Integer(),
                sa.ForeignKey('hex_maps.id', name='fk_landing_featured_map'),
                nullable=True,
            )
        )
        batch.add_column(sa.Column('featured_map_layer', sa.String(length=16), nullable=True))

    op.create_table(
        'campaign_landing_cards',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('campaign_id', sa.Integer(), sa.ForeignKey('campaigns.id'), nullable=False),
        sa.Column('section', sa.String(length=16), nullable=False),
        sa.Column('title', sa.String(length=120), nullable=False),
        sa.Column('subtitle', sa.String(length=160), nullable=True),
        sa.Column('body', sa.Text(), nullable=True),
        sa.Column('image_key', sa.String(length=255), nullable=True),
        sa.Column('image_alt', sa.String(length=200), nullable=True),
        sa.Column('location_name', sa.String(length=120), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index(
        'ix_campaign_landing_cards_id', 'campaign_landing_cards', ['id']
    )
    op.create_index(
        'ix_campaign_landing_cards_campaign_id', 'campaign_landing_cards', ['campaign_id']
    )


def downgrade() -> None:
    op.drop_index('ix_campaign_landing_cards_campaign_id', table_name='campaign_landing_cards')
    op.drop_index('ix_campaign_landing_cards_id', table_name='campaign_landing_cards')
    op.drop_table('campaign_landing_cards')
    with op.batch_alter_table('campaign_landing_pages', recreate='always') as batch:
        batch.drop_column('featured_map_layer')
        batch.drop_column('featured_map_id')
