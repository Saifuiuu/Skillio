"""add user_auth_providers and auth_tokens tables

Revision ID: f9e8d7c6b5a4
Revises: 748ae4ac0331
Create Date: 2026-12-25 15:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f9e8d7c6b5a4"
down_revision: str | Sequence[str] | None = "748ae4ac0331"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_auth_providers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("provider_user_id", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider",
            "provider_user_id",
            name="uq_user_auth_provider_identity",
        ),
        sa.UniqueConstraint(
            "user_id",
            "provider",
            name="uq_user_auth_provider_user",
        ),
    )
    op.create_index(
        op.f("ix_user_auth_providers_user_id"),
        "user_auth_providers",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_type", sa.String(length=30), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_auth_tokens_user_id"),
        "auth_tokens",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_auth_tokens_token_type"),
        "auth_tokens",
        ["token_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_auth_tokens_token_hash"),
        "auth_tokens",
        ["token_hash"],
        unique=True,
    )

    # Backfill existing local password accounts (preserves all existing users & records).
    op.execute(
        """
        INSERT INTO user_auth_providers (id, user_id, provider, provider_user_id)
        SELECT gen_random_uuid(), id, 'local', id::text
        FROM users
        WHERE password_hash IS NOT NULL
        ON CONFLICT DO NOTHING
        """
    )
    # Backfill existing Google accounts (provider_user_id NULL until next Google sign-in records sub).
    op.execute(
        """
        INSERT INTO user_auth_providers (id, user_id, provider, provider_user_id)
        SELECT gen_random_uuid(), id, 'google', NULL
        FROM users
        WHERE auth_provider = 'google'
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_auth_tokens_token_hash"), table_name="auth_tokens")
    op.drop_index(op.f("ix_auth_tokens_token_type"), table_name="auth_tokens")
    op.drop_index(op.f("ix_auth_tokens_user_id"), table_name="auth_tokens")
    op.drop_table("auth_tokens")

    op.drop_index(
        op.f("ix_user_auth_providers_user_id"), table_name="user_auth_providers"
    )
    op.drop_table("user_auth_providers")
