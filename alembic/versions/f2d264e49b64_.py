"""empty message

Revision ID: f2d264e49b64
Revises: 59dcb2ee6510
Create Date: 2026-12-23 20:20:27.989615

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "f2d264e49b64"
down_revision: str | Sequence[str] | None = "59dcb2ee6510"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
