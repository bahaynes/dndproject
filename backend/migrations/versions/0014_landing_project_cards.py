"""Landing page build-board projects: gold goal and funded amount on cards

Revision ID: 0014_landing_project_cards
Revises: 0013_landing_cards_and_map
Create Date: 2026-12-01 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0014_landing_project_cards'
down_revision: Union[str, None] = '0013_landing_cards_and_map'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('campaign_landing_cards') as batch:
        batch.add_column(sa.Column('goal_gp', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('funded_gp', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('campaign_landing_cards') as batch:
        batch.drop_column('funded_gp')
        batch.drop_column('goal_gp')
