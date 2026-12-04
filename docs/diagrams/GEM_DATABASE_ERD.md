```mermaid
erDiagram
    %% =========================================================
    %% 1. POSTGRESQL + PGVECTOR SCHEMA (docs/database/data_base.sql)
    %% =========================================================

    sources {
        uuid id PK
        text name
        text base_url
    }
    source_documents {
        uuid id PK
        uuid source_id FK
        text url
        text locale
    }
    eras {
        uuid id PK
        text slug
    }
    era_translations {
        uuid era_id PK,FK
        text locale PK
        text name
    }
    figures {
        uuid id PK
        uuid era_id FK
    }
    figure_translations {
        uuid figure_id PK,FK
        text locale PK
        text name
    }
    characters {
        uuid id PK
        uuid figure_id FK
        uuid era_id FK
    }
    character_translations {
        uuid character_id PK,FK
        text locale PK
        text name
    }
    stories {
        uuid id PK
        uuid era_id FK
        uuid figure_id FK
    }
    story_translations {
        uuid story_id PK,FK
        text locale PK
        text title
    }
    areas {
        uuid id PK
        text slug
    }
    area_translations {
        uuid area_id PK,FK
        text locale PK
        text name
    }
    place_categories {
        uuid id PK
        text slug
    }
    place_category_translations {
        uuid category_id PK,FK
        text locale PK
        text name
    }
    places {
        uuid id PK
        uuid area_id FK
        uuid category_id FK
        text position_status
        float map_x
        float map_y
        text approval_status
        timestamptz updated_at
    }
    place_translations {
        uuid place_id PK,FK
        text locale PK
        text name
        text description
    }
    place_relations {
        uuid place_id PK,FK
        uuid related_place_id PK,FK
        int sort_order
    }
    place_aliases {
        uuid id PK
        uuid place_id FK
        text locale
        text alias
    }
    artefacts {
        uuid id PK
        uuid era_id FK
        uuid place_id FK
        text approval_status
    }
    artefact_translations {
        uuid artefact_id PK,FK
        text locale PK
        text name
    }
    artefact_figures {
        uuid artefact_id PK,FK
        uuid figure_id PK,FK
    }
    artefact_relations {
        uuid artefact_id PK,FK
        uuid related_artefact_id PK,FK
    }
    tours {
        uuid id PK
        int duration_minutes
        text approval_status
    }
    tour_translations {
        uuid tour_id PK,FK
        text locale PK
        text name
    }
    tour_stops {
        uuid tour_id PK,FK
        int stop_order PK
        uuid place_id FK
    }
    interests {
        uuid id PK
        text slug
    }
    interest_translations {
        uuid interest_id PK,FK
        text locale PK
        text name
    }
    tour_interests {
        uuid tour_id PK,FK
        uuid interest_id PK,FK
    }
    jobs {
        uuid id PK
        text status
    }
    approved_content {
        uuid id PK
        text locale
        text approval_status
    }
    content_sources {
        uuid content_id PK,FK
        uuid source_document_id PK,FK
    }
    content_reviews {
        uuid id PK
        uuid content_id FK
        text decision
    }
    content_chunks {
        uuid id PK
        uuid content_id FK
        text locale
        vector embedding
    }
    accounts {
        uuid id PK
        text issuer
        text subject
        text locale
    }
    saved_places {
        uuid account_id PK,FK
        uuid place_id PK,FK
    }
    saved_artefacts {
        uuid account_id PK,FK
        uuid artefact_id PK,FK
    }
    saved_tours {
        uuid account_id PK,FK
        uuid tour_id PK,FK
    }
    tour_progress {
        uuid id PK
        uuid account_id FK
        uuid tour_id FK
    }
    tour_progress_stops {
        uuid progress_id PK,FK
        int stop_order PK
    }
    conversations {
        uuid id PK
        uuid account_id FK
    }
    conversation_turns {
        uuid id PK
        uuid conversation_id FK
        text role
        text content
    }
    turn_sources {
        uuid turn_id PK,FK
        uuid content_id PK,FK
    }
    sessions {
        text id PK
        uuid account_id FK
        timestamptz expires_at
    }
    auth_states {
        text state PK
        text nonce
        timestamptz expires_at
    }
    confirmation_tokens {
        text token PK
        uuid account_id FK
        uuid conversation_id FK
        timestamptz expires_at
    }
    idempotency_keys {
        uuid request_id PK
        text message_hash
        int status_code
        jsonb response_body
    }
    chat_rate_limit_events {
        uuid id PK
        text client_key
        timestamptz created_at
    }
    agent_runs {
        uuid id PK
        uuid request_id
        text status
    }
    agent_run_steps {
        uuid id PK
        uuid run_id FK
        text specialist
    }
    agent_events {
        uuid id PK
        uuid run_id FK
        text event_type
    }

    sources ||--o{ source_documents : "has"
    eras ||--o{ era_translations : "translated_in"
    eras ||--o{ figures : "contains"
    eras ||--o{ characters : "bounds"
    eras ||--o{ stories : "context"
    eras ||--o{ artefacts : "dates"
    figures ||--o{ figure_translations : "translated_in"
    figures ||--o{ characters : "portrayed_by"
    figures ||--o{ stories : "featured_in"
    figures ||--o{ artefact_figures : "depicted_in"
    characters ||--o{ character_translations : "translated_in"
    stories ||--o{ story_translations : "translated_in"
    areas ||--o{ area_translations : "translated_in"
    areas ||--o{ places : "contains"
    place_categories ||--o{ place_category_translations : "translated_in"
    place_categories ||--o{ places : "categorizes"
    places ||--o{ place_translations : "translated_in"
    places ||--o{ place_relations : "nearby"
    places ||--o{ place_aliases : "aliased_as"
    places ||--o{ artefacts : "houses"
    places ||--o{ tour_stops : "visited_at"
    places ||--o{ saved_places : "saved_by"
    artefacts ||--o{ artefact_translations : "translated_in"
    artefacts ||--o{ artefact_figures : "depicts"
    artefacts ||--o{ artefact_relations : "related_to"
    artefacts ||--o{ saved_artefacts : "saved_by"
    tours ||--o{ tour_translations : "translated_in"
    tours ||--o{ tour_stops : "includes"
    tours ||--o{ tour_interests : "tagged_with"
    tours ||--o{ saved_tours : "saved_by"
    tours ||--o{ tour_progress : "tracked_in"
    interests ||--o{ interest_translations : "translated_in"
    interests ||--o{ tour_interests : "groups"
    approved_content ||--o{ content_sources : "cited_from"
    source_documents ||--o{ content_sources : "supports"
    approved_content ||--o{ content_reviews : "reviewed_by"
    approved_content ||--o{ content_chunks : "chunked_into"
    approved_content ||--o{ turn_sources : "substantiates"
    accounts ||--o{ saved_places : "saves"
    accounts ||--o{ saved_artefacts : "saves"
    accounts ||--o{ saved_tours : "saves"
    accounts ||--o{ tour_progress : "tracks"
    accounts ||--o{ conversations : "owns"
    accounts ||--o{ sessions : "authenticates"
    accounts ||--o{ confirmation_tokens : "confirms"
    tour_progress ||--o{ tour_progress_stops : "marks"
    conversations ||--o{ conversation_turns : "contains"
    conversations ||--o{ confirmation_tokens : "bound_to"
    conversation_turns ||--o{ turn_sources : "cites"
    agent_runs ||--o{ agent_run_steps : "executes"
    agent_runs ||--o{ agent_events : "emits"

    %% =========================================================
    %% 2. UC-11 LOCAL SQLITE STORE (back/app/uc11_store.py)
    %% =========================================================

    sqlite_login_states {
        text state PK
        text nonce
        text browser_token
        text return_to
        int used
        real created_at
    }
    sqlite_auth_codes {
        text code PK
        text id_token
        int used
    }
    sqlite_accounts {
        text account_id PK
        text display_name
        text locale
    }
    sqlite_sessions {
        text session_id PK
        text account_id FK
        text display_name
        text csrf_token
        real expires_at
        int revoked
    }
    sqlite_items {
        text kind PK
        text item_id PK
        text status
        text stops_json
    }
    sqlite_favourites {
        text account_id PK,FK
        text kind PK,FK
        text item_id PK,FK
    }
    sqlite_tour_progress {
        text account_id PK,FK
        text tour_id PK
        text visited_stops_json
    }
    sqlite_conversations {
        text conv_id PK
        text browser_token
        text account_id FK
        int saved
    }
    sqlite_confirmation_tokens {
        text token PK
        text conv_id FK
        text account_id FK
        real expires_at
        int used
    }

    sqlite_accounts ||--o{ sqlite_sessions : "owns"
    sqlite_accounts ||--o{ sqlite_favourites : "saves"
    sqlite_items ||--o{ sqlite_favourites : "favourited_as"
    sqlite_accounts ||--o{ sqlite_tour_progress : "tracks"
    sqlite_accounts ||--o{ sqlite_conversations : "owns"
    sqlite_conversations ||--o{ sqlite_confirmation_tokens : "bound_to"
    sqlite_accounts ||--o{ sqlite_confirmation_tokens : "issued_to"
```
