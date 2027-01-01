"""timezone-aware timestamps

Converts the timestamp columns to timestamps with a timezone, and adds indexes to the log tables.

Servers used to get a copy of the default prefix, which now replaces the default instead of being added to it. Pass
the old default to remove those copies, so the servers follow DISCORD_PREFIX again:

    alembic -x old_prefix='!' upgrade head

Revision ID: 32c9e602811d
Revises: 7c1e5f0a94b3
Create Date: 2026-10-21 23:45:42.959021

"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '32c9e602811d'
down_revision: Union[str, Sequence[str], None] = '7c1e5f0a94b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIMESTAMP_COLUMNS = [
    ('command_log', 'timestamp'),
    ('error_log', 'timestamp'),
    ('guild_config', 'created_at'),
    ('guild_config', 'updated_at'),
    ('user_data', 'created_at'),
    ('user_data', 'updated_at'),
]


def set_timezone(enabled: bool) -> None:
    """Convert the timestamp columns. The values were always in UTC, only the type didn't say so."""
    if op.get_context().dialect.name == 'sqlite':
        return  # Stores dates as text, without a timezone in both cases
    for table, column in TIMESTAMP_COLUMNS:
        op.alter_column(
            table,
            column,
            existing_type=sa.DateTime(timezone=not enabled),
            type_=sa.DateTime(timezone=enabled),
            existing_nullable=False,
            postgresql_using=f"\"{column}\" AT TIME ZONE 'UTC'",
        )


def upgrade() -> None:
    """Upgrade schema."""
    set_timezone(True)
    op.create_index(op.f('ix_command_log_timestamp'), 'command_log', ['timestamp'], unique=False)
    op.create_index(op.f('ix_error_log_timestamp'), 'error_log', ['timestamp'], unique=False)

    old_prefix = context.get_x_argument(as_dictionary=True).get('old_prefix')
    if old_prefix:
        guild_config = sa.table('guild_config', sa.column('prefix', sa.String))
        op.execute(guild_config.update().where(guild_config.c.prefix == old_prefix).values(prefix=None))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_error_log_timestamp'), table_name='error_log')
    op.drop_index(op.f('ix_command_log_timestamp'), table_name='command_log')
    set_timezone(False)
