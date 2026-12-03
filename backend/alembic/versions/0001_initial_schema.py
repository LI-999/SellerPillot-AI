"""Initial schema for SellerPilot AI (8 core tables).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-03 00:00:00+00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT_ID = (
    sa.BigInteger()
    .with_variant(mysql.BIGINT(unsigned=True), "mysql")
    .with_variant(sa.Integer(), "sqlite")
)


def upgrade() -> None:
    op.create_table(
        "amazon_store",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_name", sa.String(length=128), nullable=False),
        sa.Column("seller_id", sa.String(length=64), nullable=False),
        sa.Column("marketplace_id", sa.String(length=32), nullable=False),
        sa.Column("region", sa.String(length=16), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("sync_mode", sa.String(length=16), nullable=False, server_default=sa.text("'mock'")),
        sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
        sa.Column("default_lead_time_days", sa.Integer(), nullable=False, server_default=sa.text("15")),
        sa.Column("default_safety_stock_days", sa.Integer(), nullable=False, server_default=sa.text("7")),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("seller_id", "marketplace_id", name="uq_store_seller_marketplace"),
        sa.CheckConstraint(
            "default_lead_time_days BETWEEN 1 AND 180",
            name="ck_store_lead_time_range",
        ),
        sa.CheckConstraint(
            "default_safety_stock_days BETWEEN 0 AND 90",
            name="ck_store_safety_stock_range",
        ),
    )

    op.create_table(
        "amazon_product",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_id", BIGINT_ID, nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("asin", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("category", sa.String(length=128), nullable=True),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False, server_default=sa.text("0.00")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["amazon_store.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("store_id", "sku", name="uq_product_store_sku"),
    )
    op.create_index("idx_product_store_asin", "amazon_product", ["store_id", "asin"], unique=False)

    op.create_table(
        "amazon_order",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_id", BIGINT_ID, nullable=False),
        sa.Column("amazon_order_id", sa.String(length=64), nullable=False),
        sa.Column("purchase_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("order_status", sa.String(length=32), nullable=False),
        sa.Column("order_total", sa.Numeric(precision=12, scale=2), nullable=False, server_default=sa.text("0.00")),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["amazon_store.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("store_id", "amazon_order_id", name="uq_order_store_amazon_id"),
    )
    op.create_index(
        "idx_order_store_date_status",
        "amazon_order",
        ["store_id", "purchase_date", "order_status"],
        unique=False,
    )

    op.create_table(
        "amazon_order_item",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_id", BIGINT_ID, nullable=False),
        sa.Column("order_id", BIGINT_ID, nullable=False),
        sa.Column("amazon_order_item_id", sa.String(length=64), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("asin", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("item_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["amazon_order.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["store_id"], ["amazon_store.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("store_id", "amazon_order_item_id", name="uq_order_item_store_id"),
        sa.CheckConstraint("quantity >= 0", name="ck_order_item_quantity_non_negative"),
    )
    op.create_index("idx_order_item_order_id", "amazon_order_item", ["order_id"], unique=False)
    op.create_index(
        "idx_order_item_store_sku",
        "amazon_order_item",
        ["store_id", "sku"],
        unique=False,
    )

    op.create_table(
        "amazon_inventory",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_id", BIGINT_ID, nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("asin", sa.String(length=32), nullable=False),
        sa.Column("fulfillable_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("reserved_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("inbound_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("inbound_eligible_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["amazon_store.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("store_id", "sku", name="uq_inventory_store_sku"),
        sa.CheckConstraint(
            "inbound_eligible_qty <= inbound_qty",
            name="ck_inventory_eligible_le_inbound",
        ),
    )

    op.create_table(
        "sync_job",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_id", BIGINT_ID, nullable=False),
        sa.Column("sync_mode", sa.String(length=16), nullable=False),
        sa.Column("job_type", sa.String(length=32), nullable=False, server_default=sa.text("'FULL'")),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.Column("products_synced", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("orders_synced", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("inventory_synced", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["amazon_store.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_sync_job_store_created", "sync_job", ["store_id", "created_at"], unique=False)

    op.create_table(
        "replenishment_plan",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_id", BIGINT_ID, nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("asin", sa.String(length=32), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=False),
        sa.Column("safety_stock_days", sa.Integer(), nullable=False),
        sa.Column("sales_30d", sa.Integer(), nullable=False),
        sa.Column("daily_sales", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("fulfillable_qty", sa.Integer(), nullable=False),
        sa.Column("eligible_inbound_qty", sa.Integer(), nullable=False),
        sa.Column("target_stock", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("recommended_qty", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("calculation_snapshot", sa.JSON(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["amazon_store.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_replenishment_store_status_sku",
        "replenishment_plan",
        ["store_id", "status", "sku"],
        unique=False,
    )

    op.create_table(
        "agent_conversation",
        sa.Column("id", BIGINT_ID, autoincrement=True, nullable=False),
        sa.Column("store_id", BIGINT_ID, nullable=False),
        sa.Column("conversation_uuid", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("messages_json", sa.JSON(), nullable=False),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["amazon_store.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversation_uuid", name="uq_agent_conv_uuid"),
    )
    op.create_index(
        "idx_agent_conv_store_active",
        "agent_conversation",
        ["store_id", "last_active_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_agent_conv_store_active", table_name="agent_conversation")
    op.drop_table("agent_conversation")
    op.drop_index("idx_replenishment_store_status_sku", table_name="replenishment_plan")
    op.drop_table("replenishment_plan")
    op.drop_index("idx_sync_job_store_created", table_name="sync_job")
    op.drop_table("sync_job")
    op.drop_table("amazon_inventory")
    op.drop_index("idx_order_item_store_sku", table_name="amazon_order_item")
    op.drop_index("idx_order_item_order_id", table_name="amazon_order_item")
    op.drop_table("amazon_order_item")
    op.drop_index("idx_order_store_date_status", table_name="amazon_order")
    op.drop_table("amazon_order")
    op.drop_index("idx_product_store_asin", table_name="amazon_product")
    op.drop_table("amazon_product")
    op.drop_table("amazon_store")
