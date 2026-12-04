"""Create the minimal UC-08 repository integration-test schema.

Apply only to a disposable, empty PostgreSQL database for
``test_tour_repository_postgres.py``. This is not the canonical GEM schema and
must not be applied to a production or canonical-schema database. The canonical
schema reference is ``docs/database/data_base.sql``; its initial Alembic
migration is maintained separately.

Revision ID: 001_create_tour_schema
Revises:
Create Date: 2026-12-02 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "001_create_tour_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "interests",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_interests_slug"),
    )

    op.create_table(
        "tours",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "tour_translations",
        sa.Column("tour_id", sa.String(), nullable=False),
        sa.Column("locale", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("review_status", sa.String(), nullable=False, server_default="in_review"),
        sa.ForeignKeyConstraint(
            ["tour_id"], ["tours.id"], name="fk_tour_translations_tour_id_tours"
        ),
        sa.PrimaryKeyConstraint("tour_id", "locale"),
    )

    op.create_table(
        "tour_interests",
        sa.Column("tour_id", sa.String(), nullable=False),
        sa.Column("interest_id", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tour_id"], ["tours.id"], name="fk_tour_interests_tour_id_tours"
        ),
        sa.ForeignKeyConstraint(
            ["interest_id"], ["interests.id"], name="fk_tour_interests_interest_id_interests"
        ),
        sa.PrimaryKeyConstraint("tour_id", "interest_id"),
    )

    op.create_table(
        "places",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("position_status", sa.String(), nullable=False, server_default="unavailable"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "place_translations",
        sa.Column("place_id", sa.String(), nullable=False),
        sa.Column("locale", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["place_id"], ["places.id"], name="fk_place_translations_place_id_places"
        ),
        sa.PrimaryKeyConstraint("place_id", "locale"),
    )

    op.create_table(
        "tour_stops",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("tour_id", sa.String(), nullable=False),
        sa.Column("place_id", sa.String(), nullable=False),
        sa.Column("stop_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tour_id"], ["tours.id"], name="fk_tour_stops_tour_id_tours"
        ),
        sa.ForeignKeyConstraint(
            ["place_id"], ["places.id"], name="fk_tour_stops_place_id_places"
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "approved_content",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("ref_place_id", sa.String(), nullable=True),
        sa.Column("ref_tour_id", sa.String(), nullable=True),
        sa.Column("approval_status", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["ref_place_id"], ["places.id"], name="fk_approved_content_ref_place_id_places"
        ),
        sa.ForeignKeyConstraint(
            ["ref_tour_id"], ["tours.id"], name="fk_approved_content_ref_tour_id_tours"
        ),
        sa.UniqueConstraint("ref_tour_id", name="uq_approved_content_ref_tour_id"),
        sa.PrimaryKeyConstraint("id"),
    )

    # Indexes used by PostgresTourRepository queries
    op.create_index("ix_tour_translations_locale", "tour_translations", ["locale"])
    op.create_index("ix_tour_interests_tour_id", "tour_interests", ["tour_id"])
    op.create_index("ix_tour_stops_tour_id", "tour_stops", ["tour_id"])
    op.create_index("ix_tour_stops_stop_order", "tour_stops", ["stop_order"])
    op.create_index("ix_place_translations_locale", "place_translations", ["locale"])
    op.create_index("ix_approved_content_ref_place_id", "approved_content", ["ref_place_id"])
    op.create_index(
        "ix_approved_content_approval_status", "approved_content", ["approval_status"]
    )
    op.create_index("ix_approved_content_ref_tour_id", "approved_content", ["ref_tour_id"])


def downgrade() -> None:
    op.drop_index("ix_approved_content_approval_status", table_name="approved_content")
    op.drop_index("ix_approved_content_ref_tour_id", table_name="approved_content")
    op.drop_index("ix_approved_content_ref_place_id", table_name="approved_content")
    op.drop_index("ix_place_translations_locale", table_name="place_translations")
    op.drop_index("ix_tour_stops_stop_order", table_name="tour_stops")
    op.drop_index("ix_tour_stops_tour_id", table_name="tour_stops")
    op.drop_index("ix_tour_interests_tour_id", table_name="tour_interests")
    op.drop_index("ix_tour_translations_locale", table_name="tour_translations")

    op.drop_table("approved_content")
    op.drop_table("tour_stops")
    op.drop_table("place_translations")
    op.drop_table("places")
    op.drop_table("tour_interests")
    op.drop_table("tour_translations")
    op.drop_table("tours")
    op.drop_table("interests")
