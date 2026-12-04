# GEM Database Documentation

## Schema Reference vs. Executable Migrations

- `data_base.sql` is the **reference design of the schema**, versioned in its own header (currently v1.3).
- The **executable source of truth** is the Alembic migrations located in `back/migrations/versions/`.
- Any schema change requires a **new Alembic migration** in `back/migrations/versions/` **AND** an update to `data_base.sql` (including its version in the header) in the **SAME pull request**.
- The initial Alembic migration for the full canonical schema has **NOT** been written yet. A team member writes it manually.
- `back/migrations/versions/001_create_tour_schema.py` is a minimal UC-08 repository-test schema for disposable databases only. It does not initialize this canonical schema and must not be applied to production.
