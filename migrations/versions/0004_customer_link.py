"""customer link: a secret, unguessable token per bill for the no-login customer page

Revision ID: d7a1e5c3b9f0
Revises: c4218628971a
Create Date: 2026-12-17 06:00:00

"""
import secrets

import sqlalchemy as sa
from alembic import op

revision = "d7a1e5c3b9f0"
down_revision = "c4218628971a"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("bills") as batch:
        batch.add_column(sa.Column("customer_token", sa.String(43), nullable=True))
        batch.create_index("ix_bills_customer_token", ["customer_token"], unique=True)
    conn = op.get_bind()
    for (bill_id,) in conn.execute(sa.text("SELECT id FROM bills")).all():
        conn.execute(sa.text("UPDATE bills SET customer_token = :t WHERE id = :i"),
                     {"t": secrets.token_urlsafe(24), "i": bill_id})


def downgrade():
    with op.batch_alter_table("bills") as batch:
        batch.drop_index("ix_bills_customer_token")
        batch.drop_column("customer_token")
