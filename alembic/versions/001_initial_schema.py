"""Initial schema – taxpayers, features, risk_scores, compliance_flags, audit_logs

Revision ID: 001
Revises:
Create Date: 2026-04-23
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "taxpayers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("taxpayer_id", sa.String(50), nullable=False),
        sa.Column("registered_name", sa.String(255), nullable=False),
        sa.Column("sector", sa.String(100), nullable=True),
        sa.Column("turnover_band", sa.String(20), nullable=True),
        sa.Column("region", sa.String(100), nullable=True),
        sa.Column("registration_date", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("has_permanent_home_in_kenya", sa.Boolean(), server_default="false"),
        sa.Column("days_present_current_year", sa.Integer(), server_default="0"),
        sa.Column("average_days_present_last_two_years", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("taxpayer_id"),
    )
    op.create_index("ix_taxpayers_taxpayer_id", "taxpayers", ["taxpayer_id"])

    op.create_table(
        "features",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("taxpayer_id", sa.String(50), nullable=False),
        sa.Column("feature_vector", sa.JSON(), nullable=True),
        sa.Column("computed_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["taxpayer_id"], ["taxpayers.taxpayer_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_features_taxpayer_id", "features", ["taxpayer_id"])

    op.create_table(
        "risk_scores",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("taxpayer_id", sa.String(50), nullable=False),
        sa.Column("ml_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("rule_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("final_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("risk_band", sa.String(20), nullable=False, server_default="'LOW'"),
        sa.Column("model_version", sa.String(20), nullable=False, server_default="'1.0'"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["taxpayer_id"], ["taxpayers.taxpayer_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_scores_taxpayer_id", "risk_scores", ["taxpayer_id"])
    op.create_index("ix_risk_scores_created_at", "risk_scores", ["created_at"])

    op.create_table(
        "compliance_flags",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("taxpayer_id", sa.String(50), nullable=False),
        sa.Column("rule_id", sa.String(20), nullable=False),
        sa.Column("rule_name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("severity", sa.String(20), nullable=False, server_default="'medium'"),
        sa.Column("score_impact", sa.Float(), server_default="0"),
        sa.Column("status", sa.String(30), nullable=False, server_default="'New'"),
        sa.Column("assigned_to", sa.String(100), nullable=True),
        sa.Column("period", sa.String(20), nullable=True),
        sa.Column("amount_ksh", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["taxpayer_id"], ["taxpayers.taxpayer_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_compliance_flags_taxpayer_id", "compliance_flags", ["taxpayer_id"])
    op.create_index("ix_compliance_flags_status", "compliance_flags", ["status"])
    op.create_index("ix_compliance_flags_created_at", "compliance_flags", ["created_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("compliance_flags")
    op.drop_table("risk_scores")
    op.drop_table("features")
    op.drop_table("taxpayers")
