"""merge heads

Revision ID: 47ecf55dd67b
Revises: 6ffe94f1e310, 20261225_msg_meta
Create Date: 2026-12-25 13:06:05.960826

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "47ecf55dd67b"
down_revision: str | Sequence[str] | None = ("6ffe94f1e310", "20261225_msg_meta")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
