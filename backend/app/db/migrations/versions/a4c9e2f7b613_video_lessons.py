"""v4.0: video_lessons / video_progress (视频课改版)

只增不改旧表: 新增视频课课程表与逐轮学习记录表。
doc 用 sqlalchemy.JSON (不是 JSONB), sqlite 测试与 PG16 生产共用同一份 DDL。

Revision ID: a4c9e2f7b613
Revises: e7a2c4f0b913
Create Date: 2026-12-22 03:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4c9e2f7b613"
down_revision: str | None = "e7a2c4f0b913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "video_lessons",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("book", sa.String(length=32), nullable=False),
        sa.Column("lesson_no", sa.Integer(), nullable=False),
        sa.Column("title_en", sa.String(length=256), nullable=False, server_default=""),
        sa.Column("title_zh", sa.String(length=256), nullable=False, server_default=""),
        sa.Column("doc", sa.JSON(), nullable=False),
        sa.Column("video_path", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_video_lessons_book", "video_lessons", ["book"], unique=False)
    op.create_index(
        "ix_video_lessons_lesson_no", "video_lessons", ["lesson_no"], unique=False
    )
    op.create_index("ix_video_lessons_status", "video_lessons", ["status"], unique=False)
    op.create_index(
        "ix_video_lessons_book_lesson_no",
        "video_lessons",
        ["book", "lesson_no"],
        unique=True,
    )

    op.create_table(
        "video_progress",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("lesson_id", sa.String(length=36), nullable=False),
        sa.Column("turn_key", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="follow"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("best_score", sa.Float(), nullable=True),
        sa.Column("last_score", sa.Float(), nullable=True),
        sa.Column("best_detail", sa.JSON(), nullable=True),
        sa.Column("hints_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["lesson_id"], ["video_lessons.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_video_progress_user_id", "video_progress", ["user_id"], unique=False
    )
    op.create_index(
        "ix_video_progress_lesson_id", "video_progress", ["lesson_id"], unique=False
    )
    op.create_index(
        "ix_video_progress_user_lesson_turn_mode",
        "video_progress",
        ["user_id", "lesson_id", "turn_key", "mode"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_video_progress_user_lesson_turn_mode", table_name="video_progress"
    )
    op.drop_index("ix_video_progress_lesson_id", table_name="video_progress")
    op.drop_index("ix_video_progress_user_id", table_name="video_progress")
    op.drop_table("video_progress")
    op.drop_index("ix_video_lessons_book_lesson_no", table_name="video_lessons")
    op.drop_index("ix_video_lessons_status", table_name="video_lessons")
    op.drop_index("ix_video_lessons_lesson_no", table_name="video_lessons")
    op.drop_index("ix_video_lessons_book", table_name="video_lessons")
    op.drop_table("video_lessons")
