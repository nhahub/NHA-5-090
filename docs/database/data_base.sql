-- =====================================================================
-- Egyptian Grand Museum (GEM) - PostgreSQL schema v1.3 (decisions applied: one era per artefact,
-- sessions/tokens/idempotency in PostgreSQL, is_stale = 365 days, translated place categories)
-- Requires: PostgreSQL 15+, pgvector >= 0.5 (HNSW), pg_trgm
-- =====================================================================
-- v1.3 = v1.2 aligned with the project documents (AI.md + UC-1..UC-12):
--  * approval_status = the six statuses of the visibility matrix (Report 7)
--    and views are filtered by environment (public | demo), D10.
--  * D3 (who may set which status) enforced by a trigger.
--  * REQ27: every indexable record needs a source (content_sources).
--  * UC-1 home content, UC-8 tour interests, UC-4 related artefacts,
--    image alt text (REQ29), place aliases for the Map Explorer (5.3).
--  * Tour stop reasons are written by the Tour Planner at runtime
--    (UC-9 / UC-8), so tour_stop_translations was removed.
--  * accounts keep only the provider subject id (UC-11); no e-mail.
--  * Logging tables follow Report 10.10 (status vocabulary 6.1, D5).
-- Per-connection settings (set by server config, never by the client):
--   ALTER ROLE app_role SET app.environment = 'demo';   -- default 'public'
--   Reviewer session: SET LOCAL app.actor = 'Dr. Name';
--                     SET LOCAL app.actor_role = 'curator' | 'team_reviewer';
-- =====================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ---------------------------------------------------------------------
-- 0. Shared types
-- ---------------------------------------------------------------------
CREATE DOMAIN locale_code AS text
    CHECK (VALUE ~ '^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$');

-- Visibility matrix (Report 7): indexed in public = public_approved only;
-- indexed in demo = demo_approved + public_approved.
CREATE TYPE approval_status   AS ENUM ('draft', 'pending_review', 'demo_approved',
                                       'public_approved', 'rejected', 'withdrawn');
CREATE TYPE reviewer_role     AS ENUM ('team_reviewer', 'curator');
CREATE TYPE review_status     AS ENUM ('machine_translated', 'in_review', 'reviewed');
CREATE TYPE position_status   AS ENUM ('verified', 'unverified', 'unavailable');
CREATE TYPE safety_outcome    AS ENUM ('allow', 'qualify', 'clarify', 'redirect', 'block');
CREATE TYPE content_type      AS ENUM ('story', 'era', 'artefact', 'place', 'character', 'tour');
CREATE TYPE message_role      AS ENUM ('visitor', 'assistant');
CREATE TYPE input_kind        AS ENUM ('text', 'voice_transcript');
CREATE TYPE response_status   AS ENUM ('ok', 'partial', 'degraded', 'error');   -- Report 6.1 (public response)
CREATE TYPE step_status       AS ENUM ('ok', 'not_found', 'error', 'timeout');   -- Report 6.1 (specialist) + timeout log
CREATE TYPE job_status        AS ENUM ('queued', 'running', 'succeeded', 'failed', 'cancelled');
CREATE TYPE processing_status AS ENUM ('pending', 'processing', 'ready', 'failed');
CREATE TYPE conversation_scope AS ENUM ('none', 'ephemeral', 'saved');

CREATE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Environment comes from server configuration only (D10); fail-safe = public.
CREATE FUNCTION current_env() RETURNS text AS $$
    SELECT CASE WHEN current_setting('app.environment', true) = 'demo' THEN 'demo' ELSE 'public' END;
$$ LANGUAGE sql STABLE;

CREATE FUNCTION is_indexable(p_status approval_status, p_env text) RETURNS boolean AS $$
    SELECT p_status = 'public_approved' OR (p_env = 'demo' AND p_status = 'demo_approved');
$$ LANGUAGE sql IMMUTABLE;

-- NFR5: a record is stale when its last update is older than app.stale_days (default 365).
CREATE FUNCTION is_stale(p_updated timestamptz) RETURNS boolean AS $$
    SELECT p_updated < now() - make_interval(
        days => COALESCE(NULLIF(current_setting('app.stale_days', true), '')::integer, 365));
$$ LANGUAGE sql STABLE;

-- ---------------------------------------------------------------------
-- 1. Sources
-- ---------------------------------------------------------------------
CREATE TABLE sources (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title             text NOT NULL,
    author            text,
    publisher         text,
    url               text,
    publication_year  integer,
    source_type       text NOT NULL DEFAULT 'other',
    reliability_level text,
    license           text,
    rights_notes      text,
    retrieved_at      timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE source_documents (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id         uuid NOT NULL REFERENCES sources(id) ON DELETE RESTRICT,
    title             text NOT NULL,
    locale            locale_code,
    document_type     text,
    file_storage_key  text,
    processing_status processing_status NOT NULL DEFAULT 'pending',
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, source_id)
);
CREATE INDEX ix_source_documents_source ON source_documents(source_id);

-- ---------------------------------------------------------------------
-- 2. Content entities (publication state lives ONLY in approved_content)
-- ---------------------------------------------------------------------
CREATE TABLE eras (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug       text NOT NULL UNIQUE,
    start_year integer,                          -- negative = BCE
    end_year   integer,
    source_id  uuid REFERENCES sources(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (start_year IS NULL OR end_year IS NULL OR start_year <= end_year)
);

CREATE TABLE era_translations (
    era_id        uuid NOT NULL REFERENCES eras(id) ON DELETE CASCADE,
    locale        locale_code NOT NULL,
    name          text NOT NULL,
    summary       text,
    review_status review_status NOT NULL DEFAULT 'in_review',
    reviewed_by   text,
    reviewed_at   timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (era_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

CREATE TABLE figures (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug       text NOT NULL UNIQUE,
    birth_year integer,
    death_year integer,
    source_id  uuid REFERENCES sources(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (birth_year IS NULL OR death_year IS NULL OR birth_year <= death_year)
);

CREATE TABLE figure_translations (
    figure_id     uuid NOT NULL REFERENCES figures(id) ON DELETE CASCADE,
    locale        locale_code NOT NULL,
    name          text NOT NULL,
    biography     text,
    review_status review_status NOT NULL DEFAULT 'in_review',
    reviewed_by   text,
    reviewed_at   timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (figure_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

CREATE TABLE characters (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug           text NOT NULL UNIQUE,
    figure_id      uuid NOT NULL UNIQUE REFERENCES figures(id),
    era_id         uuid NOT NULL REFERENCES eras(id),   -- era shown in chat and sent to the Guard
    lifetime_start integer NOT NULL,
    lifetime_end   integer NOT NULL,
    persona_config jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    CHECK (lifetime_start <= lifetime_end)
);

CREATE TABLE character_translations (
    character_id   uuid NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    locale         locale_code NOT NULL,
    display_name   text NOT NULL,
    intro          text,
    roleplay_label text NOT NULL,                -- "role-play" label (REQ11)
    voice_notes    text,                         -- prompt C.3 {{voice_notes}}
    out_of_era_reply text,                       -- reviewed in-role refusal line (REQ21, AI.md 13.5)
    review_status  review_status NOT NULL DEFAULT 'in_review',
    reviewed_by    text,
    reviewed_at    timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (character_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

CREATE TABLE stories (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug                  text NOT NULL UNIQUE,
    kind                  text NOT NULL DEFAULT 'story' CHECK (kind IN ('home', 'story')),
    display_order         integer NOT NULL DEFAULT 0,
    image_storage_key     text,                     -- main image (REQ1)
    image_source_id       uuid REFERENCES sources(id),
    primary_action_target text,                     -- e.g. '/map' (REQ1: exactly one primary action)
    visit_info_url        text CHECK (visit_info_url IS NULL OR visit_info_url ~ '^https://'),  -- REQ2 handoff link
    created_at            timestamptz NOT NULL DEFAULT now(),
    updated_at            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_home_complete CHECK (kind <> 'home' OR (
        image_storage_key IS NOT NULL AND primary_action_target IS NOT NULL
        AND visit_info_url IS NOT NULL))
);
CREATE UNIQUE INDEX ux_single_home ON stories(kind) WHERE kind = 'home';

CREATE TABLE story_translations (
    story_id      uuid NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    locale        locale_code NOT NULL,
    title         text NOT NULL,
    body          text NOT NULL,
    image_alt            text,                       -- required when reviewed and the story has an image (REQ29)
    primary_action_label text,
    review_status review_status NOT NULL DEFAULT 'in_review',
    reviewed_by   text,
    reviewed_at   timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (story_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

-- ---------------------------------------------------------------------
-- 3. Map (museum-area discovery map; NO routing / navigation graph)
-- ---------------------------------------------------------------------
CREATE TABLE areas (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug                   text NOT NULL UNIQUE,
    area_type              text NOT NULL DEFAULT 'floor'
                               CHECK (area_type IN ('floor', 'outdoor', 'zone')),
    level                  integer,
    floor_plan_storage_key text,
    source_id              uuid REFERENCES sources(id),
    created_at             timestamptz NOT NULL DEFAULT now(),
    updated_at             timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE area_translations (
    area_id       uuid NOT NULL REFERENCES areas(id) ON DELETE CASCADE,
    locale        locale_code NOT NULL,
    name          text NOT NULL,
    description   text,
    review_status review_status NOT NULL DEFAULT 'in_review',
    reviewed_by   text,
    reviewed_at   timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (area_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

CREATE TABLE place_categories (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug          text NOT NULL UNIQUE,
    display_order integer NOT NULL DEFAULT 0,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE place_category_translations (
    category_id uuid NOT NULL REFERENCES place_categories(id) ON DELETE CASCADE,
    locale      locale_code NOT NULL,
    label       text NOT NULL,                   -- filter label (REQ3, REQ17)
    PRIMARY KEY (category_id, locale)
);

CREATE TABLE places (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug             text NOT NULL UNIQUE,
    area_id          uuid REFERENCES areas(id),
    category         text NOT NULL REFERENCES place_categories(slug),
    room_code        text,
    position_status  position_status NOT NULL DEFAULT 'unavailable',
    map_x            double precision,
    map_y            double precision,
    geometry         jsonb,
    source_id        uuid REFERENCES sources(id),
    visitor_metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_xy_pair CHECK ((map_x IS NULL) = (map_y IS NULL)),
    CONSTRAINT chk_position_unavailable CHECK (
        position_status <> 'unavailable'
        OR (map_x IS NULL AND map_y IS NULL AND geometry IS NULL)),
    CONSTRAINT chk_position_verified CHECK (
        position_status <> 'verified'
        OR (source_id IS NOT NULL AND (map_x IS NOT NULL OR geometry IS NOT NULL)))
);
CREATE INDEX ix_places_area ON places(area_id);
CREATE INDEX ix_places_category ON places(category);

CREATE TABLE place_translations (
    place_id            uuid NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    locale              locale_code NOT NULL,
    name                text NOT NULL,
    name_normalized     text,                    -- filled by the app with the Map Explorer normalisation (5.3 step 1)
    description         text,
    accessibility_notes text,
    review_status       review_status NOT NULL DEFAULT 'in_review',
    reviewed_by         text,
    reviewed_at         timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (place_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

CREATE TABLE place_relations (
    place_id        uuid NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    nearby_place_id uuid NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    relation_type   text NOT NULL DEFAULT 'nearby',
    sort_order      integer NOT NULL DEFAULT 0,  -- "stored order" (5.3 step 5)
    source_id       uuid REFERENCES sources(id),
    PRIMARY KEY (place_id, nearby_place_id, relation_type),
    CHECK (place_id <> nearby_place_id)
);
CREATE INDEX ix_place_relations_nearby ON place_relations(nearby_place_id);

-- Aliases for exact / normalised / fuzzy matching (Map Explorer 5.3, step 2)
CREATE TABLE place_aliases (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    place_id         uuid NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    locale           locale_code NOT NULL,
    alias            text NOT NULL,
    alias_normalized text NOT NULL,
    UNIQUE (place_id, locale, alias_normalized)
);
CREATE INDEX ix_place_aliases_norm ON place_aliases(alias_normalized);

-- ---------------------------------------------------------------------
-- 4. Artefacts
-- ---------------------------------------------------------------------
CREATE TABLE artefacts (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug                text NOT NULL UNIQUE,
    place_id            uuid REFERENCES places(id),      -- NULL = location unavailable
    era_id              uuid NOT NULL REFERENCES eras(id),   -- one era per artefact (A.6, UC-4)
    image_storage_key   text,
    image_source_id     uuid REFERENCES sources(id),
    historical_metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_artefacts_place ON artefacts(place_id);
CREATE INDEX ix_artefacts_era ON artefacts(era_id);

CREATE TABLE artefact_translations (
    artefact_id   uuid NOT NULL REFERENCES artefacts(id) ON DELETE CASCADE,
    locale        locale_code NOT NULL,
    title         text NOT NULL,
    description   text,
    image_alt     text,                          -- required when reviewed and the artefact has an image (REQ29)
    review_status review_status NOT NULL DEFAULT 'in_review',
    reviewed_by   text,
    reviewed_at   timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (artefact_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);


CREATE TABLE artefact_figures (
    artefact_id       uuid NOT NULL REFERENCES artefacts(id) ON DELETE CASCADE,
    figure_id         uuid NOT NULL REFERENCES figures(id) ON DELETE RESTRICT,
    relationship_type text,
    PRIMARY KEY (artefact_id, figure_id)
);
CREATE INDEX ix_artefact_figures_figure ON artefact_figures(figure_id);

-- "Related content" of an artefact page (REQ6, UC-4)
CREATE TABLE artefact_relations (
    artefact_id         uuid NOT NULL REFERENCES artefacts(id) ON DELETE CASCADE,
    related_artefact_id uuid NOT NULL REFERENCES artefacts(id) ON DELETE CASCADE,
    sort_order          integer NOT NULL DEFAULT 0,
    PRIMARY KEY (artefact_id, related_artefact_id),
    CHECK (artefact_id <> related_artefact_id)
);

-- ---------------------------------------------------------------------
-- 5. Tours
-- ---------------------------------------------------------------------
CREATE TABLE tours (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug             text NOT NULL UNIQUE,
    duration_minutes integer NOT NULL CHECK (duration_minutes > 0),   -- needed by the 'fits within' rule (D7)
    difficulty       text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tour_translations (
    tour_id       uuid NOT NULL REFERENCES tours(id) ON DELETE CASCADE,
    locale        locale_code NOT NULL,
    title         text NOT NULL,
    description   text,
    review_status review_status NOT NULL DEFAULT 'in_review',
    reviewed_by   text,
    reviewed_at   timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tour_id, locale),
    CHECK (review_status <> 'reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);

CREATE TABLE tour_stops (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id          uuid NOT NULL REFERENCES tours(id) ON DELETE CASCADE,
    place_id         uuid NOT NULL REFERENCES places(id),
    artefact_id      uuid REFERENCES artefacts(id),
    stop_order       integer NOT NULL CHECK (stop_order > 0),
    duration_minutes integer CHECK (duration_minutes > 0),
    UNIQUE (id, tour_id),
    UNIQUE (tour_id, stop_order) DEFERRABLE INITIALLY DEFERRED
);
CREATE INDEX ix_tour_stops_place ON tour_stops(place_id);
-- NOTE: stops carry no reason. The Tour Planner writes it at runtime from approved
-- content and cites it (UC-8, UC-9 'Stops are authored data and carry no reason').

-- Closed interest vocabulary (AI.md 13.5: content team confirms the list)
CREATE TABLE interests (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug       text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE interest_translations (
    interest_id uuid NOT NULL REFERENCES interests(id) ON DELETE CASCADE,
    locale      locale_code NOT NULL,
    label       text NOT NULL,
    PRIMARY KEY (interest_id, locale)
);
CREATE TABLE tour_interests (
    tour_id     uuid NOT NULL REFERENCES tours(id) ON DELETE CASCADE,
    interest_id uuid NOT NULL REFERENCES interests(id) ON DELETE RESTRICT,
    PRIMARY KEY (tour_id, interest_id)
);
CREATE INDEX ix_tour_interests_interest ON tour_interests(interest_id);


-- ---------------------------------------------------------------------
-- 6. Jobs: the ONLY durable queue (no Redis in v1)
-- Claim jobs with:
--   UPDATE jobs SET status='running', locked_at=now(), locked_by=:worker, attempts=attempts+1
--   WHERE id = (SELECT id FROM jobs
--               WHERE status='queued' AND available_at <= now()
--               ORDER BY available_at FOR UPDATE SKIP LOCKED LIMIT 1)
--   RETURNING *;
-- ---------------------------------------------------------------------
CREATE TABLE jobs (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    job_type        text NOT NULL,               -- embed_content, purge_expired_conversations, purge_expired_logs, purge_expired_short_lived, ...
    idempotency_key text NOT NULL UNIQUE,
    status          job_status NOT NULL DEFAULT 'queued',
    payload         jsonb NOT NULL DEFAULT '{}'::jsonb,
    attempts        integer NOT NULL DEFAULT 0,
    max_attempts    integer NOT NULL DEFAULT 5 CHECK (max_attempts > 0),
    available_at    timestamptz NOT NULL DEFAULT now(),
    locked_at       timestamptz,
    locked_by       text,
    completed_at    timestamptz,
    last_error_code text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_jobs_claim ON jobs(available_at) WHERE status = 'queued';

-- ---------------------------------------------------------------------
-- 7. Approved content (single source of truth for publication state)
-- ---------------------------------------------------------------------
CREATE TABLE approved_content (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    content_type     content_type NOT NULL,
    ref_story_id     uuid UNIQUE REFERENCES stories(id),
    ref_era_id       uuid UNIQUE REFERENCES eras(id),
    ref_artefact_id  uuid UNIQUE REFERENCES artefacts(id),
    ref_place_id     uuid UNIQUE REFERENCES places(id),
    ref_character_id uuid UNIQUE REFERENCES characters(id),
    ref_tour_id      uuid UNIQUE REFERENCES tours(id),
    museum_scope     text NOT NULL DEFAULT 'gem',
    era_id           uuid REFERENCES eras(id),             -- era tag (retrieval filter, 7.2)
    topic_tags       text[] NOT NULL DEFAULT '{}',         -- topic tags (7.2)
    approval_status  approval_status NOT NULL DEFAULT 'draft',
    owner_name       text NOT NULL,
    reviewer_name    text,
    reviewer_role    reviewer_role,
    version          integer NOT NULL DEFAULT 1 CHECK (version > 0),
    approved_at      timestamptz,
    withdrawn_at     timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_exactly_one_ref CHECK (
        num_nonnulls(ref_story_id, ref_era_id, ref_artefact_id,
                     ref_place_id, ref_character_id, ref_tour_id) = 1),
    CONSTRAINT chk_ref_matches_type CHECK (
        CASE content_type
            WHEN 'story'     THEN ref_story_id IS NOT NULL
            WHEN 'era'       THEN ref_era_id IS NOT NULL
            WHEN 'artefact'  THEN ref_artefact_id IS NOT NULL
            WHEN 'place'     THEN ref_place_id IS NOT NULL
            WHEN 'character' THEN ref_character_id IS NOT NULL
            WHEN 'tour'      THEN ref_tour_id IS NOT NULL
        END),
    -- Demo Approved = named team reviewer; Public Approved = curator (D3, Report 7)
    CONSTRAINT chk_approved_has_reviewer CHECK (
        approval_status NOT IN ('demo_approved', 'public_approved')
        OR (reviewer_name IS NOT NULL AND reviewer_role IS NOT NULL AND approved_at IS NOT NULL)),
    CONSTRAINT chk_public_needs_curator CHECK (
        approval_status <> 'public_approved' OR reviewer_role = 'curator')
);
CREATE INDEX ix_approved_content_filter
    ON approved_content(approval_status, museum_scope, era_id);
CREATE INDEX ix_approved_content_topics ON approved_content USING gin (topic_tags);

-- Sources of a record (REQ27 "source"; feeds provenance.source_ids and citations)
CREATE TABLE content_sources (
    content_id uuid NOT NULL REFERENCES approved_content(id) ON DELETE CASCADE,
    source_id  uuid NOT NULL REFERENCES sources(id) ON DELETE RESTRICT,
    PRIMARY KEY (content_id, source_id)
);
CREATE INDEX ix_content_sources_source ON content_sources(source_id);

-- An indexable record must have at least one source. Deferred, so a seed can insert
-- the record and its sources in one transaction.
CREATE FUNCTION trg_indexable_needs_source() RETURNS trigger AS $$
BEGIN
    IF NEW.approval_status IN ('demo_approved', 'public_approved')
       AND NOT EXISTS (SELECT 1 FROM content_sources WHERE content_id = NEW.id) THEN
        RAISE EXCEPTION 'content % cannot be % without a source (REQ27)', NEW.id, NEW.approval_status;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER indexable_needs_source
    AFTER INSERT OR UPDATE OF approval_status ON approved_content
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION trg_indexable_needs_source();

-- ---------------------------------------------------------------------
-- 8. Review history (append-only) + automatic logging
-- Actor for the log comes from the session: SET LOCAL app.actor = 'Dr. Name';
-- ---------------------------------------------------------------------
CREATE TABLE content_reviews (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    content_id      uuid NOT NULL REFERENCES approved_content(id) ON DELETE RESTRICT,
    content_version integer NOT NULL,
    from_status     approval_status,
    to_status       approval_status NOT NULL,
    reviewer_name   text NOT NULL,
    reviewer_role   text,                        -- team_reviewer | curator | system
    note            text,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_content_reviews_content ON content_reviews(content_id, created_at);

CREATE FUNCTION trg_reject_modification() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '% is append-only (% rejected)', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER content_reviews_append_only
    BEFORE UPDATE OR DELETE ON content_reviews
    FOR EACH ROW EXECUTE FUNCTION trg_reject_modification();
CREATE TRIGGER content_reviews_no_truncate
    BEFORE TRUNCATE ON content_reviews
    FOR EACH STATEMENT EXECUTE FUNCTION trg_reject_modification();
-- At deploy time also: REVOKE UPDATE, DELETE, TRUNCATE ON content_reviews FROM app_role;

CREATE FUNCTION trg_log_content_review() RETURNS trigger AS $$
BEGIN
    INSERT INTO content_reviews (content_id, content_version, from_status, to_status,
                                 reviewer_name, reviewer_role, note)
    VALUES (NEW.id, NEW.version,
            CASE WHEN TG_OP = 'UPDATE' THEN OLD.approval_status END,
            NEW.approval_status,
            COALESCE(NULLIF(current_setting('app.actor', true), ''), 'system'),
            COALESCE(NULLIF(current_setting('app.actor_role', true), ''), 'system'),
            NULLIF(current_setting('app.note', true), ''));
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- 9. RAG chunks (pgvector only)
-- ---------------------------------------------------------------------
CREATE TABLE content_chunks (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    content_id         uuid NOT NULL REFERENCES approved_content(id) ON DELETE CASCADE,
    content_version    integer NOT NULL,
    source_id          uuid NOT NULL REFERENCES sources(id),
    source_document_id uuid,                     -- NULL for curator-authored text without a file
    locale             locale_code NOT NULL,
    chunk_index        integer NOT NULL,
    chunk_text         text NOT NULL,
    page_number        integer,
    -- Policy A: ALWAYS copied by trigger from the translation; callers cannot set it.
    review_status      review_status NOT NULL DEFAULT 'in_review',
    -- DIMENSION IS A PLACEHOLDER: set after choosing the Arabic+English embedding model.
    embedding          vector(1024) NOT NULL,
    embedding_model    text NOT NULL,
    created_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (content_id, locale, chunk_index),
    FOREIGN KEY (source_document_id, source_id)
        REFERENCES source_documents (id, source_id)
);
CREATE INDEX ix_content_chunks_locale_content ON content_chunks(locale, content_id);
CREATE INDEX ix_content_chunks_embedding
    ON content_chunks USING hnsw (embedding vector_cosine_ops);

-- Review status of the translation that matches a content row + locale.
CREATE FUNCTION content_translation_status(p_content uuid, p_locale locale_code)
RETURNS review_status AS $$
    SELECT CASE ac.content_type
        WHEN 'story'     THEN (SELECT t.review_status FROM story_translations t
                               WHERE t.story_id = ac.ref_story_id AND t.locale = p_locale)
        WHEN 'era'       THEN (SELECT t.review_status FROM era_translations t
                               WHERE t.era_id = ac.ref_era_id AND t.locale = p_locale)
        WHEN 'artefact'  THEN (SELECT t.review_status FROM artefact_translations t
                               WHERE t.artefact_id = ac.ref_artefact_id AND t.locale = p_locale)
        WHEN 'place'     THEN (SELECT t.review_status FROM place_translations t
                               WHERE t.place_id = ac.ref_place_id AND t.locale = p_locale)
        WHEN 'character' THEN (SELECT t.review_status FROM character_translations t
                               WHERE t.character_id = ac.ref_character_id AND t.locale = p_locale)
        WHEN 'tour'      THEN (SELECT t.review_status FROM tour_translations t
                               WHERE t.tour_id = ac.ref_tour_id AND t.locale = p_locale)
    END
    FROM approved_content ac WHERE ac.id = p_content;
$$ LANGUAGE sql STABLE;

-- Chunks: only for INDEXABLE content (demo_approved / public_approved) at its CURRENT version.
-- The environment filter is applied at query time (view indexable_chunks), not here, and only for locales
-- that have a translation. review_status is taken from that translation.
CREATE FUNCTION trg_chunk_guard() RETURNS trigger AS $$
DECLARE
    ac approved_content%ROWTYPE;
    st review_status;
BEGIN
    SELECT * INTO ac FROM approved_content WHERE id = NEW.content_id;
    IF NOT FOUND OR ac.approval_status NOT IN ('demo_approved', 'public_approved')
       OR ac.version <> NEW.content_version THEN
        RAISE EXCEPTION 'content % is not indexable at version %', NEW.content_id, NEW.content_version;
    END IF;
    st := content_translation_status(NEW.content_id, NEW.locale);
    IF st IS NULL THEN
        RAISE EXCEPTION 'content % has no % translation', NEW.content_id, NEW.locale;
    END IF;
    NEW.review_status := st;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER chunk_guard
    BEFORE INSERT OR UPDATE OF content_id, content_version, locale, review_status ON content_chunks
    FOR EACH ROW EXECUTE FUNCTION trg_chunk_guard();

-- Leaving the indexable states (demo_approved / public_approved) always bumps the
-- version (so a re-approval gets a fresh embed job); any version change or
-- withdrawal deletes the old chunks immediately (Report 7.4: withdraw within 5 min).
-- demo_approved -> public_approved keeps the chunks (same text, same version).
CREATE FUNCTION trg_content_changed_before() RETURNS trigger AS $$
DECLARE
    old_idx boolean := OLD.approval_status IN ('demo_approved', 'public_approved');
    new_idx boolean := NEW.approval_status IN ('demo_approved', 'public_approved');
BEGIN
    IF old_idx AND NOT new_idx AND NEW.version = OLD.version THEN
        NEW.version := OLD.version + 1;
    END IF;
    IF (old_idx AND NOT new_idx) OR NEW.version <> OLD.version THEN
        DELETE FROM content_chunks WHERE content_id = NEW.id;
    END IF;
    IF NEW.approval_status = 'withdrawn' AND OLD.approval_status <> 'withdrawn' THEN
        NEW.withdrawn_at := now();
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER content_changed_before
    BEFORE UPDATE OF approval_status, version ON approved_content
    FOR EACH ROW EXECUTE FUNCTION trg_content_changed_before();

-- D3: who may set which status. Public Approved and Withdrawn: curator only.
-- Pending Review, Demo Approved, Rejected: team reviewer or curator. System changes
-- (auto-withdrawal below) set app.system_change = 'on' and skip the check.
CREATE FUNCTION trg_enforce_status_roles() RETURNS trigger AS $$
DECLARE
    actor      text := NULLIF(current_setting('app.actor', true), '');
    actor_role text := NULLIF(current_setting('app.actor_role', true), '');
BEGIN
    IF current_setting('app.system_change', true) = 'on' THEN
        RETURN NEW;
    END IF;
    IF NEW.approval_status IN ('public_approved', 'withdrawn') THEN
        IF actor_role IS DISTINCT FROM 'curator' THEN
            RAISE EXCEPTION 'status % may only be set by a curator (D3)', NEW.approval_status;
        END IF;
    ELSIF NEW.approval_status IN ('pending_review', 'demo_approved', 'rejected') THEN
        IF actor_role IS NULL OR actor_role NOT IN ('team_reviewer', 'curator') THEN
            RAISE EXCEPTION 'status % may only be set by a named reviewer (D3)', NEW.approval_status;
        END IF;
    END IF;
    IF NEW.approval_status IN ('demo_approved', 'public_approved') THEN
        NEW.reviewer_name := COALESCE(actor, NEW.reviewer_name);
        NEW.reviewer_role := COALESCE(actor_role::reviewer_role, NEW.reviewer_role);
        NEW.approved_at   := now();
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER content_status_roles
    BEFORE UPDATE OF approval_status ON approved_content
    FOR EACH ROW WHEN (OLD.approval_status IS DISTINCT FROM NEW.approval_status)
    EXECUTE FUNCTION trg_enforce_status_roles();

CREATE FUNCTION trg_content_enqueue_embed() RETURNS trigger AS $$
DECLARE needs boolean;
BEGIN
    IF NEW.approval_status NOT IN ('demo_approved', 'public_approved') THEN
        RETURN NULL;
    END IF;
    IF TG_OP = 'INSERT' THEN
        needs := true;
    ELSE
        needs := OLD.approval_status NOT IN ('demo_approved', 'public_approved')
                 OR OLD.version <> NEW.version;
    END IF;
    IF needs THEN
        INSERT INTO jobs (job_type, idempotency_key, payload)
        VALUES ('embed_content',
                NEW.id::text || ':' || NEW.version::text,
                jsonb_build_object('content_id', NEW.id, 'version', NEW.version))
        ON CONFLICT (idempotency_key) DO NOTHING;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER content_enqueue_embed
    AFTER INSERT OR UPDATE OF approval_status, version ON approved_content
    FOR EACH ROW EXECUTE FUNCTION trg_content_enqueue_embed();

CREATE TRIGGER content_log_insert
    AFTER INSERT ON approved_content
    FOR EACH ROW EXECUTE FUNCTION trg_log_content_review();
CREATE TRIGGER content_log_status
    AFTER UPDATE OF approval_status ON approved_content
    FOR EACH ROW WHEN (OLD.approval_status IS DISTINCT FROM NEW.approval_status)
    EXECUTE FUNCTION trg_log_content_review();

-- ---------------------------------------------------------------------
-- 10. Fail-safe auto-withdrawal: ANY real change to the data behind indexable
-- content sends it back to 'pending_review' with version+1 (chunks are deleted by
-- the trigger above). Direct UPDATEs can therefore never leave stale chunks.
-- ---------------------------------------------------------------------
CREATE FUNCTION withdraw_content_for(p_type content_type, p_ref uuid) RETURNS void AS $$
BEGIN
    IF p_ref IS NULL THEN RETURN; END IF;
    PERFORM set_config('app.note', 'auto-withdrawn: underlying content changed', true);
    PERFORM set_config('app.system_change', 'on', true);
    UPDATE approved_content ac
    SET approval_status = 'pending_review', version = ac.version + 1
    WHERE ac.approval_status IN ('demo_approved', 'public_approved')
      AND ac.content_type = p_type
      AND COALESCE(ac.ref_story_id, ac.ref_era_id, ac.ref_artefact_id,
                   ac.ref_place_id, ac.ref_character_id, ac.ref_tour_id) = p_ref;
    PERFORM set_config('app.system_change', '', true);
    PERFORM set_config('app.note', '', true);
END;
$$ LANGUAGE plpgsql;

-- Trigger args: (content_type, column holding the owning entity's id)
CREATE FUNCTION trg_withdraw_on_change() RETURNS trigger AS $$
DECLARE
    old_j jsonb;
    new_j jsonb;
    ref   uuid;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        old_j := to_jsonb(OLD) - 'updated_at';
        new_j := to_jsonb(NEW) - 'updated_at';
        IF old_j = new_j THEN RETURN NULL; END IF;   -- no real change
        ref := (new_j ->> TG_ARGV[1])::uuid;
    ELSIF TG_OP = 'DELETE' THEN
        ref := (to_jsonb(OLD) ->> TG_ARGV[1])::uuid;
    ELSE
        ref := (to_jsonb(NEW) ->> TG_ARGV[1])::uuid;
    END IF;
    PERFORM withdraw_content_for(TG_ARGV[0]::content_type, ref);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- translations
CREATE TRIGGER withdraw_story_tr AFTER INSERT OR UPDATE OR DELETE ON story_translations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('story', 'story_id');
CREATE TRIGGER withdraw_era_tr AFTER INSERT OR UPDATE OR DELETE ON era_translations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('era', 'era_id');
CREATE TRIGGER withdraw_artefact_tr AFTER INSERT OR UPDATE OR DELETE ON artefact_translations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('artefact', 'artefact_id');
CREATE TRIGGER withdraw_place_tr AFTER INSERT OR UPDATE OR DELETE ON place_translations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('place', 'place_id');
CREATE TRIGGER withdraw_character_tr AFTER INSERT OR UPDATE OR DELETE ON character_translations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('character', 'character_id');
CREATE TRIGGER withdraw_tour_tr AFTER INSERT OR UPDATE OR DELETE ON tour_translations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('tour', 'tour_id');

-- base entities
CREATE TRIGGER withdraw_story AFTER UPDATE ON stories
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('story', 'id');
CREATE TRIGGER withdraw_era AFTER UPDATE ON eras
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('era', 'id');
CREATE TRIGGER withdraw_artefact AFTER UPDATE ON artefacts
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('artefact', 'id');
CREATE TRIGGER withdraw_place AFTER UPDATE ON places
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('place', 'id');
CREATE TRIGGER withdraw_character AFTER UPDATE ON characters
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('character', 'id');
CREATE TRIGGER withdraw_tour AFTER UPDATE ON tours
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('tour', 'id');

-- link tables owned by an entity
CREATE TRIGGER withdraw_artefact_figures AFTER INSERT OR UPDATE OR DELETE ON artefact_figures
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('artefact', 'artefact_id');
CREATE TRIGGER withdraw_place_relations AFTER INSERT OR UPDATE OR DELETE ON place_relations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('place', 'place_id');
CREATE TRIGGER withdraw_tour_stops AFTER INSERT OR UPDATE OR DELETE ON tour_stops
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('tour', 'tour_id');

CREATE TRIGGER withdraw_tour_interests AFTER INSERT OR UPDATE OR DELETE ON tour_interests
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('tour', 'tour_id');
CREATE TRIGGER withdraw_artefact_relations AFTER INSERT OR UPDATE OR DELETE ON artefact_relations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_on_change('artefact', 'artefact_id');

-- figure data feeds the character that is based on the figure
CREATE FUNCTION trg_withdraw_figure() RETURNS trigger AS $$
DECLARE
    fid uuid;
    cid uuid;
BEGIN
    IF TG_OP = 'UPDATE'
       AND to_jsonb(OLD) - 'updated_at' = to_jsonb(NEW) - 'updated_at' THEN
        RETURN NULL;
    END IF;
    IF TG_TABLE_NAME = 'figures' THEN
        fid := CASE WHEN TG_OP = 'DELETE' THEN OLD.id ELSE NEW.id END;
    ELSE
        fid := CASE WHEN TG_OP = 'DELETE' THEN OLD.figure_id ELSE NEW.figure_id END;
    END IF;
    SELECT id INTO cid FROM characters WHERE figure_id = fid;
    PERFORM withdraw_content_for('character', cid);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER withdraw_figures AFTER UPDATE ON figures
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_figure();
CREATE TRIGGER withdraw_figure_tr AFTER INSERT OR UPDATE OR DELETE ON figure_translations
    FOR EACH ROW EXECUTE FUNCTION trg_withdraw_figure();

-- ---------------------------------------------------------------------
-- 11. Accounts and saved state
-- ---------------------------------------------------------------------
CREATE TABLE accounts (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    external_subject_id text NOT NULL UNIQUE,    -- identity provider subject: the only identifier kept (UC-11, A.6)
    display_name        text,                    -- GET /api/v1/me
    locale_preference   locale_code,             -- GET/PUT /api/v1/me/preferences
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    deleted_at          timestamptz
);
-- No password, no password hash and no e-mail: sign-up, confirmation and recovery
-- run on the identity provider's pages (D9).
-- Hard delete = DELETE FROM accounts (cascades to everything owned by the account).
-- Grace period / identity-provider deletion are product decisions.

CREATE TABLE saved_places (
    account_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    place_id   uuid NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    saved_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, place_id)
);

CREATE TABLE saved_artefacts (
    account_id  uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    artefact_id uuid NOT NULL REFERENCES artefacts(id) ON DELETE CASCADE,
    saved_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, artefact_id)
);

CREATE TABLE saved_tours (
    account_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    tour_id    uuid NOT NULL REFERENCES tours(id) ON DELETE CASCADE,
    saved_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, tour_id)
);

CREATE TABLE tour_progress (
    account_id      uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    tour_id         uuid NOT NULL REFERENCES tours(id) ON DELETE CASCADE,
    current_stop_id uuid,
    status          text NOT NULL DEFAULT 'in_progress'
                        CHECK (status IN ('in_progress', 'completed')),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, tour_id),
    FOREIGN KEY (current_stop_id, tour_id)
        REFERENCES tour_stops (id, tour_id) ON DELETE SET NULL (current_stop_id)
);

CREATE TABLE tour_progress_stops (
    account_id   uuid NOT NULL,
    tour_id      uuid NOT NULL,
    stop_id      uuid NOT NULL,
    completed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, tour_id, stop_id),
    FOREIGN KEY (account_id, tour_id)
        REFERENCES tour_progress (account_id, tour_id) ON DELETE CASCADE,
    FOREIGN KEY (stop_id, tour_id)
        REFERENCES tour_stops (id, tour_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 12. Saved conversations ONLY (ephemeral conversations live in sessions.state)
-- ---------------------------------------------------------------------
CREATE TABLE conversations (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id      uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    character_id    uuid REFERENCES characters(id),
    locale          locale_code NOT NULL,
    retention_until timestamptz,                 -- NULL = keep until the visitor deletes it
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_conversations_account ON conversations(account_id, created_at DESC);
CREATE INDEX ix_conversations_retention ON conversations(retention_until)
    WHERE retention_until IS NOT NULL;

CREATE TABLE conversation_turns (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            message_role NOT NULL,
    input           input_kind NOT NULL DEFAULT 'text',
    content         text NOT NULL,
    locale          locale_code,
    translation_status text CHECK (translation_status IN ('original', 'machine_unreviewed')),  -- REQ17 label survives saving
    guard_decision  safety_outcome,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_conversation_turns_conv ON conversation_turns(conversation_id, created_at);

-- Citations are SNAPSHOTS: they survive chunk deletion/re-indexing, so old
-- conversations keep their exact references. chunk_id/content_id are informational.
CREATE TABLE turn_sources (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    turn_id            uuid NOT NULL REFERENCES conversation_turns(id) ON DELETE CASCADE,
    position           integer NOT NULL,
    source_id          uuid NOT NULL REFERENCES sources(id),
    source_document_id uuid,
    page_number        integer,
    citation_label     text NOT NULL,            -- label shown to the visitor
    content_id         uuid REFERENCES approved_content(id) ON DELETE SET NULL,
    content_version    integer,
    chunk_id           uuid,                     -- NO FK on purpose (chunks are replaced on re-index)
    created_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (turn_id, position),
    FOREIGN KEY (source_document_id, source_id)
        REFERENCES source_documents (id, source_id)
);
CREATE INDEX ix_turn_sources_source ON turn_sources(source_id);

CREATE FUNCTION purge_expired_conversations() RETURNS integer AS $$
DECLARE n integer;
BEGIN
    DELETE FROM conversations
    WHERE retention_until IS NOT NULL AND retention_until < now();
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- 12b. Sessions and short-lived state (no Redis in v1: AI.md tech stack table)
-- Only hashes of cookies/tokens are stored. Cleaned by purge_expired_short_lived().
-- Rate limiting (D1: 20/min) is counted in the API process, not in the database.
-- ---------------------------------------------------------------------
CREATE TABLE sessions (
    id_hash    text PRIMARY KEY,                 -- hash of the session cookie
    account_id uuid REFERENCES accounts(id) ON DELETE CASCADE,   -- NULL = signed-out visitor
    state      jsonb NOT NULL DEFAULT '{}'::jsonb,  -- ephemeral conversation: last turns + entities (4.4); 24 h
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);
CREATE INDEX ix_sessions_expires ON sessions(expires_at);
CREATE INDEX ix_sessions_account ON sessions(account_id);

-- Login: state and nonce are single-use and bound to the browser that started it (UC-11)
CREATE TABLE auth_states (
    state_hash           text PRIMARY KEY,
    nonce                text NOT NULL,
    code_verifier        text NOT NULL,          -- PKCE
    browser_binding_hash text NOT NULL,
    return_to            text,
    expires_at           timestamptz NOT NULL,
    used_at              timestamptz
);
CREATE INDEX ix_auth_states_expires ON auth_states(expires_at);

-- One-time confirmation for 'save_conversation' (REQ25)
CREATE TABLE confirmation_tokens (
    token_hash      text PRIMARY KEY,
    account_id      uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    conversation_id uuid NOT NULL,               -- may be ephemeral, so no FK
    action          text NOT NULL CHECK (action IN ('save_conversation')),
    expires_at      timestamptz NOT NULL,
    used_at         timestamptz
);
CREATE INDEX ix_confirmation_tokens_expires ON confirmation_tokens(expires_at);

-- Idempotency (D2): same request_id with another message => request_id_reused; kept 10 minutes
CREATE TABLE idempotency_keys (
    request_id   uuid PRIMARY KEY,
    message_hash text NOT NULL,
    response     jsonb,
    expires_at   timestamptz NOT NULL
);
CREATE INDEX ix_idempotency_expires ON idempotency_keys(expires_at);

-- Shared UC-05 visitor rate limiting. Visitor keys are SHA-256 hashes, not raw session IDs or IPs.
CREATE TABLE chat_rate_limit_events (
    visitor_key_hash char(64) NOT NULL,
    occurred_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_chat_rate_limit_visitor_time
    ON chat_rate_limit_events(visitor_key_hash, occurred_at);
CREATE INDEX ix_chat_rate_limit_event_time
    ON chat_rate_limit_events(occurred_at);

CREATE FUNCTION purge_expired_short_lived() RETURNS integer AS $$
DECLARE n integer; k integer;
BEGIN
    DELETE FROM sessions            WHERE expires_at < now();  GET DIAGNOSTICS n = ROW_COUNT;
    DELETE FROM auth_states         WHERE expires_at < now();  GET DIAGNOSTICS k = ROW_COUNT; n := n + k;
    DELETE FROM confirmation_tokens WHERE expires_at < now();  GET DIAGNOSTICS k = ROW_COUNT; n := n + k;
    DELETE FROM idempotency_keys    WHERE expires_at < now();  GET DIAGNOSTICS k = ROW_COUNT; n := n + k;
    DELETE FROM chat_rate_limit_events WHERE occurred_at < now() - interval '1 day';
    GET DIAGNOSTICS k = ROW_COUNT; n := n + k;
    RETURN n;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- 13. Agent / audit boundary (metadata only)
-- ---------------------------------------------------------------------
CREATE TABLE agent_runs (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id         uuid NOT NULL UNIQUE,
    trace_id           text NOT NULL,
    environment        text NOT NULL CHECK (environment IN ('public', 'demo')),
    conversation_id    uuid,                     -- NO FK: may be an ephemeral (session-only) conversation
    conversation_scope conversation_scope NOT NULL DEFAULT 'none',
    locale             locale_code,
    intent             text,
    status             response_status NOT NULL DEFAULT 'ok',
    safety_outcome     safety_outcome,
    guard_reason_code  text,
    contract_version   text NOT NULL,
    message_length     integer,                  -- length only; the text is never stored (D5)
    latency_ms         integer,
    prompt_tokens      integer,
    completion_tokens  integer,
    model_id           text,                     -- debugging only, never shown to the browser
    prompt_versions    jsonb,
    error_code         text,
    created_at         timestamptz NOT NULL DEFAULT now(),
    CHECK ((conversation_scope = 'none') = (conversation_id IS NULL))
);
CREATE INDEX ix_agent_runs_trace ON agent_runs(trace_id);
CREATE INDEX ix_agent_runs_created ON agent_runs(created_at);

CREATE TABLE agent_run_steps (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_run_id     uuid NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
    step_order       integer NOT NULL,
    capability       text NOT NULL CHECK (capability IN (
                         'concierge', 'map_explorer', 'era_historian',
                         'character_guide', 'tour_planner', 'safety_guard',
                         'fallback_responder')),
    contract_version text NOT NULL,
    status           step_status NOT NULL DEFAULT 'ok',
    safety_outcome   safety_outcome,
    content_ids      uuid[] NOT NULL DEFAULT '{}',   -- cited content (Report 10.10); audit trail only
    source_ids       uuid[] NOT NULL DEFAULT '{}',   -- cited sources; audit trail only; array by design
    latency_ms       integer,
    error_code       text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (agent_run_id, step_order)
);

-- Rate-limit, duplicate and refused specialist-to-specialist events (Report 10.10, REQ8).
-- agent_run_id may be NULL: a rate-limited request never reaches the Concierge.
CREATE TABLE agent_events (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_run_id uuid REFERENCES agent_runs(id) ON DELETE CASCADE,
    trace_id     text,
    event_type   text NOT NULL CHECK (event_type IN (
                     'rate_limited', 'duplicate_request', 'request_id_reused',
                     'refused_specialist_call', 'trace_write_failed')),
    detail_code  text,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_agent_events_run ON agent_events(agent_run_id);
CREATE INDEX ix_agent_events_created ON agent_events(created_at);

-- Logs are kept 30 days (D5, configuration value). Run it from a 'purge_expired_logs' job.
CREATE FUNCTION purge_expired_logs(p_days integer DEFAULT 30) RETURNS integer AS $$
DECLARE n integer;
BEGIN
    DELETE FROM agent_runs   WHERE created_at < now() - make_interval(days => p_days);
    GET DIAGNOSTICS n = ROW_COUNT;
    DELETE FROM agent_events WHERE created_at < now() - make_interval(days => p_days);
    RETURN n;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- 13b. Search indexes (fuzzy place match 5.3, artefact/era search REQ5)
-- ---------------------------------------------------------------------
CREATE INDEX ix_place_aliases_trgm  ON place_aliases USING gin (alias_normalized gin_trgm_ops);
CREATE INDEX ix_place_tr_name_trgm  ON place_translations USING gin (name_normalized gin_trgm_ops);
CREATE INDEX ix_artefact_tr_title_trgm ON artefact_translations USING gin (title gin_trgm_ops);
CREATE INDEX ix_era_tr_name_trgm    ON era_translations USING gin (name gin_trgm_ops);

-- ---------------------------------------------------------------------
-- 13c. Accessibility guard (REQ29): a reviewed translation of a record that has an
-- image must carry a text alternative.
-- ---------------------------------------------------------------------
CREATE FUNCTION trg_require_image_alt() RETURNS trigger AS $$
DECLARE has_img boolean;
BEGIN
    IF NEW.review_status <> 'reviewed' THEN RETURN NEW; END IF;
    IF TG_TABLE_NAME = 'story_translations' THEN
        SELECT image_storage_key IS NOT NULL INTO has_img FROM stories WHERE id = NEW.story_id;
    ELSE
        SELECT image_storage_key IS NOT NULL INTO has_img FROM artefacts WHERE id = NEW.artefact_id;
    END IF;
    IF has_img AND COALESCE(btrim(NEW.image_alt), '') = '' THEN
        RAISE EXCEPTION 'a reviewed translation needs image_alt when the record has an image (REQ29)';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER require_image_alt_story BEFORE INSERT OR UPDATE ON story_translations
    FOR EACH ROW EXECUTE FUNCTION trg_require_image_alt();
CREATE TRIGGER require_image_alt_artefact BEFORE INSERT OR UPDATE ON artefact_translations
    FOR EACH ROW EXECUTE FUNCTION trg_require_image_alt();

-- ---------------------------------------------------------------------
-- 14. updated_at triggers (base tables only)
-- ---------------------------------------------------------------------
DO $$
DECLARE t record;
BEGIN
    FOR t IN
        SELECT c.table_name FROM information_schema.columns c
        JOIN information_schema.tables tb
          ON tb.table_schema = c.table_schema AND tb.table_name = c.table_name
        WHERE c.table_schema = 'public' AND c.column_name = 'updated_at'
          AND tb.table_type = 'BASE TABLE'
    LOOP
        EXECUTE format(
            'CREATE TRIGGER set_updated_at BEFORE UPDATE ON %I
             FOR EACH ROW EXECUTE FUNCTION set_updated_at()', t.table_name);
    END LOOP;
END $$;

-- ---------------------------------------------------------------------
-- 15. Public views: indexable content + reviewed translations ONLY, filtered by the
-- environment of the connection (current_env(): 'public' sees Public Approved only,
-- 'demo' also sees Demo Approved). The application reads these (never the base
-- tables) for visitor-facing pages. One row per locale; the API chooses the locale
-- and sets locale_status = other_locale_only when it falls back (REQ17).
-- updated_at is the last change of the record or its translation (NFR5); the API
-- is_stale uses the threshold app.stale_days (default 365 days).
-- ---------------------------------------------------------------------
CREATE VIEW public_stories AS
SELECT s.id, s.slug, s.kind, s.display_order, s.image_storage_key,
       s.primary_action_target, s.visit_info_url,
       t.locale, t.title, t.body, t.image_alt, t.primary_action_label,
       ac.id AS content_id, ac.version, ac.approval_status,
       GREATEST(s.updated_at, t.updated_at) AS updated_at,
       is_stale(GREATEST(s.updated_at, t.updated_at)) AS is_stale
FROM stories s
JOIN approved_content ac ON ac.ref_story_id = s.id AND is_indexable(ac.approval_status, current_env())
JOIN story_translations t ON t.story_id = s.id AND t.review_status = 'reviewed';

CREATE VIEW public_eras AS
SELECT e.id, e.slug, e.start_year, e.end_year, t.locale, t.name, t.summary,
       ac.id AS content_id, ac.version, ac.approval_status,
       GREATEST(e.updated_at, t.updated_at) AS updated_at,
       is_stale(GREATEST(e.updated_at, t.updated_at)) AS is_stale
FROM eras e
JOIN approved_content ac ON ac.ref_era_id = e.id AND is_indexable(ac.approval_status, current_env())
JOIN era_translations t ON t.era_id = e.id AND t.review_status = 'reviewed';

CREATE VIEW public_artefacts AS
SELECT a.id, a.slug, a.place_id, a.era_id, a.image_storage_key, t.locale, t.title, t.description, t.image_alt,
       ac.id AS content_id, ac.version, ac.approval_status,
       GREATEST(a.updated_at, t.updated_at) AS updated_at,
       is_stale(GREATEST(a.updated_at, t.updated_at)) AS is_stale
FROM artefacts a
JOIN approved_content ac ON ac.ref_artefact_id = a.id AND is_indexable(ac.approval_status, current_env())
JOIN artefact_translations t ON t.artefact_id = a.id AND t.review_status = 'reviewed';

-- A position is shown only when verified; it is never estimated (REQ4, REQ10).
CREATE VIEW public_places AS
SELECT p.id, p.slug, p.area_id, p.category, p.room_code,
       CASE WHEN p.position_status = 'verified' THEN 'approved' ELSE 'unavailable' END AS position_status,
       CASE WHEN p.position_status = 'verified' THEN p.map_x END      AS map_x,
       CASE WHEN p.position_status = 'verified' THEN p.map_y END      AS map_y,
       CASE WHEN p.position_status = 'verified' THEN p.geometry END   AS geometry,
       t.locale, t.name, t.name_normalized, t.description, t.accessibility_notes,
       ac.id AS content_id, ac.version, ac.approval_status,
       GREATEST(p.updated_at, t.updated_at) AS updated_at,
       is_stale(GREATEST(p.updated_at, t.updated_at)) AS is_stale
FROM places p
JOIN approved_content ac ON ac.ref_place_id = p.id AND is_indexable(ac.approval_status, current_env())
JOIN place_translations t ON t.place_id = p.id AND t.review_status = 'reviewed';

-- Neighbours stored in order; both ends must be visible in this environment.
CREATE VIEW public_place_neighbours AS
SELECT pr.place_id, pr.nearby_place_id, pr.sort_order
FROM place_relations pr
JOIN approved_content a1 ON a1.ref_place_id = pr.place_id        AND is_indexable(a1.approval_status, current_env())
JOIN approved_content a2 ON a2.ref_place_id = pr.nearby_place_id AND is_indexable(a2.approval_status, current_env())
WHERE pr.relation_type = 'nearby';

CREATE VIEW public_artefact_relations AS
SELECT r.artefact_id, r.related_artefact_id, r.sort_order
FROM artefact_relations r
JOIN approved_content a1 ON a1.ref_artefact_id = r.artefact_id         AND is_indexable(a1.approval_status, current_env())
JOIN approved_content a2 ON a2.ref_artefact_id = r.related_artefact_id AND is_indexable(a2.approval_status, current_env());

CREATE VIEW public_place_categories AS
SELECT c.slug, c.display_order, t.locale, t.label
FROM place_categories c
JOIN place_category_translations t ON t.category_id = c.id
WHERE EXISTS (SELECT 1 FROM places p
              JOIN approved_content ac ON ac.ref_place_id = p.id
                                      AND is_indexable(ac.approval_status, current_env())
              WHERE p.category = c.slug);

CREATE VIEW public_characters AS
SELECT c.id, c.slug, c.era_id, c.lifetime_start, c.lifetime_end,
       t.locale, t.display_name, t.intro, t.roleplay_label, t.voice_notes, t.out_of_era_reply,
       ac.id AS content_id, ac.version, ac.approval_status
FROM characters c
JOIN approved_content ac ON ac.ref_character_id = c.id AND is_indexable(ac.approval_status, current_env())
JOIN character_translations t ON t.character_id = c.id AND t.review_status = 'reviewed';

CREATE VIEW public_tours AS
SELECT tr.id, tr.slug, tr.duration_minutes, tr.difficulty, t.locale, t.title, t.description,
       ac.id AS content_id, ac.version, ac.approval_status,
       GREATEST(tr.updated_at, t.updated_at) AS updated_at,
       is_stale(GREATEST(tr.updated_at, t.updated_at)) AS is_stale
FROM tours tr
JOIN approved_content ac ON ac.ref_tour_id = tr.id AND is_indexable(ac.approval_status, current_env())
JOIN tour_translations t ON t.tour_id = tr.id AND t.review_status = 'reviewed';

CREATE VIEW public_tour_stops AS
SELECT ts.tour_id, ts.stop_order, ts.place_id, ts.artefact_id, ts.duration_minutes
FROM tour_stops ts
JOIN approved_content ac ON ac.ref_tour_id = ts.tour_id AND is_indexable(ac.approval_status, current_env());

CREATE VIEW public_tour_interests AS
SELECT ti.tour_id, i.slug AS interest
FROM tour_interests ti
JOIN interests i ON i.id = ti.interest_id
JOIN approved_content ac ON ac.ref_tour_id = ti.tour_id AND is_indexable(ac.approval_status, current_env());

-- Retrieval: chunks of the CURRENT version of indexable records with a reviewed translation.
CREATE VIEW indexable_chunks AS
SELECT cc.id, cc.content_id, cc.content_version, cc.source_id, cc.source_document_id,
       cc.locale, cc.chunk_index, cc.chunk_text, cc.page_number, cc.embedding,
       ac.content_type, ac.era_id, ac.topic_tags, ac.museum_scope, ac.approval_status
FROM content_chunks cc
JOIN approved_content ac ON ac.id = cc.content_id
WHERE is_indexable(ac.approval_status, current_env())
  AND cc.content_version = ac.version
  AND cc.review_status = 'reviewed';

-- Illustrative retrieval (parameterize in the application; Report 7.3):
--   SELECT id, content_id, chunk_text, source_id, source_document_id, page_number
--   FROM indexable_chunks
--   WHERE museum_scope = :museum_scope
--     AND locale = :locale
--     AND (:era_id IS NULL OR era_id = :era_id)
--   ORDER BY embedding <=> :query_embedding
--   LIMIT 8;

COMMIT;
