# ScreenShelf schema

This model supersedes the implementation diagrams in the historical Milestone 1 PDF.

## Crow's Foot ERD

```mermaid
erDiagram
    USERS ||--o{ REVIEW : writes
    TITLE ||--o{ REVIEW : receives
    USERS ||--o{ WATCHLIST_ENTRY : tracks
    TITLE ||--o{ WATCHLIST_ENTRY : appears_in
    USERS ||--o{ INTERACTION_EVENT : generates
    TITLE ||--o{ INTERACTION_EVENT : event_for
    USERS ||--o| USER_RECOMMENDATIONS : caches
    TITLE ||--o{ TITLE_NEIGHBORS : source
    TITLE ||--o{ TITLE_NEIGHBORS : neighbor
    TITLE ||--o{ EPISODE : has
    EPISODE o|--o{ WATCHLIST_ENTRY : last_watched
    TITLE ||--o{ TITLE_GENRE : categorized
    GENRE ||--o{ TITLE_GENRE : classifies
    TITLE ||--o{ CREDIT : has
    PERSON ||--o{ CREDIT : receives
    TITLE ||--o{ BOX_OFFICE : earns
    TITLE ||--o{ EXTERNAL_RATING : has
    TITLE ||--o{ TITLE_PROVIDER_IDENTITY : identifies
    USERS ||--o{ RECOMMENDATION_DISMISSAL : dismisses
    TITLE ||--o{ RECOMMENDATION_DISMISSAL : excluded_for
    USERS o|--o{ CATALOG_ISSUE : reports
    TITLE ||--o{ CATALOG_ISSUE : has
    USERS {
        bigint user_id PK
        text username UK
        text email UK
        text password_hash
        text country
        timestamptz joined_at
        user_role role
    }
    TITLE {
        bigint title_id PK
        text name
        title_format format
        boolean is_anime
        integer release_year
        text synopsis
        integer runtime_min
        text age_rating
        title_status status
        numeric avg_rating
    }
    EPISODE {
        bigint episode_id PK
        bigint title_id FK
        title_format required_format
        integer season_no
        integer episode_no
        text name
        integer duration_min
        date air_date
    }
    GENRE {
        bigint genre_id PK
        text genre_name UK
    }
    TITLE_GENRE {
        bigint title_id PK,FK
        bigint genre_id PK,FK
    }
    PERSON {
        bigint person_id PK
        text name
        date birth_date
        text nationality
    }
    CREDIT {
        bigint credit_id PK
        bigint title_id FK
        bigint person_id FK
        text role_type
        text character_name
    }
    REVIEW {
        bigint review_id PK
        bigint user_id FK
        bigint title_id FK
        integer rating
        text comment
        timestamptz created_at
    }
    WATCHLIST_ENTRY {
        bigint entry_id PK
        bigint user_id FK
        bigint title_id FK
        watch_status status
        bigint last_episode_id FK
        timestamptz added_at
        timestamptz updated_at
    }
    BOX_OFFICE {
        bigint box_office_id PK
        bigint title_id FK
        title_format required_format
        text region
        numeric gross_amount
        text currency
        date as_of_date
        date retrieved_on
        text source
    }
    ADMIN_AUDIT {
        bigint audit_id PK
        bigint actor_id
        text resource
        jsonb record_key
        text action
        text_array changed_fields
        timestamptz occurred_at
    }
    AUTH_THROTTLE {
        text bucket PK
        integer attempts
        timestamptz expires_at
    }
    EXTERNAL_RATING {
        bigint title_id PK, FK
        text provider PK
        numeric score
        integer vote_count
        text source_url
        date retrieved_on
    }
    TITLE_PROVIDER_IDENTITY {
        text provider PK
        text provider_title_id PK
        bigint title_id FK
    }
    RECOMMENDATION_DISMISSAL {
        bigint user_id PK, FK
        bigint title_id PK, FK
    }
    CATALOG_ISSUE {
        bigint issue_id PK
        bigint title_id FK
        bigint user_id FK
        text kind
        text description
        timestamptz reported_at
        timestamptz resolved_at
    }
    INTERACTION_EVENT {
        bigint id PK
        bigint user_id FK
        bigint title_id FK
        text event_type
        timestamptz created_at
    }
    RECOMMENDER_MODEL_STATE {
        boolean singleton PK
        text model_version
        timestamptz trained_at
        jsonb params
        integer title_count
    }
    TITLE_NEIGHBORS {
        text model_version PK
        bigint title_id PK,FK
        bigint neighbor_id PK,FK
        smallint rank
        real score
    }
    USER_RECOMMENDATIONS {
        bigint user_id PK,FK
        jsonb payload
        bigint based_on_event_id
        text model_version
        timestamptz computed_at
    }
```

## Participation and cardinality

Every review belongs to exactly one user and one title. Every watchlist entry belongs to exactly one user and one title. Users and titles can have zero reviews and zero watchlist entries.

Every episode belongs to exactly one series. A title may have zero episodes. Movies cannot have episodes. A watchlist entry can reference zero or one episode; an episode can be the current progress of many users. The composite foreign key also requires that the episode belongs to that entry's title.

Each credit belongs to one title and one person. A title and a person can each have zero or many credits. Each title-genre row belongs to exactly one title and one genre; either parent can have zero assignments.

Each box office record belongs to exactly one movie. A title may have zero records. Series cannot have box office records.

An interaction event belongs to exactly one user and title; either parent can have
zero or many events. A member can have zero or one cached recommendation payload.
Each title-neighbor row refers to one source title and one neighbor title. The
single-row model state is independent of member and catalog ownership.

## Relational schema

PK identifies the primary key. FK identifies foreign keys. Nullable fields are marked ?.

| Relation | Attributes |
| --- | --- |
| USERS | user_id PK, username, email, password_hash, country?, joined_at, role |
| TITLE | title_id PK, name, format, is_anime, release_year?, synopsis?, runtime_min?, age_rating?, status, avg_rating? |
| EPISODE | episode_id PK, title_id FK, required_format generated, season_no, episode_no, name, duration_min?, air_date? |
| GENRE | genre_id PK, genre_name |
| TITLE_GENRE | (title_id FK, genre_id FK) composite PK |
| PERSON | person_id PK, name, birth_date?, nationality? |
| CREDIT | credit_id PK, title_id FK, person_id FK, role_type, character_name? |
| REVIEW | review_id PK, user_id FK, title_id FK, rating, comment?, created_at |
| WATCHLIST_ENTRY | entry_id PK, user_id FK, title_id FK, status, last_episode_id FK?, added_at, updated_at? |
| BOX_OFFICE | box_office_id PK, title_id FK, required_format generated, region, gross_amount, currency, as_of_date?, retrieved_on, source |
| ADMIN_AUDIT | audit_id PK, actor_id, resource, record_key, action, changed_fields, occurred_at |
| AUTH_THROTTLE | bucket PK, attempts, expires_at |
| EXTERNAL_RATING | (title_id FK, provider) composite PK, score, vote_count?, source_url, retrieved_on |
| TITLE_PROVIDER_IDENTITY | (provider, provider_title_id) composite PK, title_id FK. UNIQUE (title_id, provider) |
| RECOMMENDATION_DISMISSAL | (user_id FK, title_id FK) composite PK |
| CATALOG_ISSUE | issue_id PK, title_id FK, user_id FK?, kind, description, reported_at, resolved_at? |
| INTERACTION_EVENT | id PK, user_id FK, title_id FK, event_type, created_at |
| RECOMMENDER_MODEL_STATE | singleton PK, model_version, trained_at, params, title_count |
| TITLE_NEIGHBORS | (model_version, title_id FK, neighbor_id FK) composite PK, rank, score |
| USER_RECOMMENDATIONS | user_id PK/FK, payload, based_on_event_id, model_version, computed_at |

Additional unique keys are lower(username), lower(email), genre_name, TITLE(title_id, format), EPISODE(title_id, episode_id), EPISODE(title_id, season_no, episode_no), REVIEW(user_id, title_id), WATCHLIST_ENTRY(user_id, title_id), CREDIT(title_id, person_id, role_type, character_name), and BOX_OFFICE(title_id, region, currency, as_of_date, source). The last two treat NULLs as equal for duplicate detection.

The current el-harvest import writes box-office sources as TMDB and Wikidata. Each report is stored with its region, ISO currency, optional reporting date, retrieval date, and source label; source labels are provider names, not source URLs. The application filters and ranks records by these fields, and never combines amounts across currencies in a currency-specific ranking.

The generated eligibility columns and aggregate cache are explained in report.md. Main functional dependencies are each primary key determining its row's attributes, the user/title pair determining the personal review and progress fields, and the title/season/episode tuple determining episode metadata.

## Instructor clarification

There are eight main entities, three associative tables, seven operational or serving tables, and two tables for external ratings and provider identities, for twenty physical tables. This count is verified from ten CREATE TABLE statements in database/schema.sql, nine in database/application.sql, and one in database/catalog_integrity.sql. CREDIT is an associative entity carrying role and character attributes; TITLE_NEIGHBORS records a versioned relationship between titles. INTERACTION_EVENT records member changes, opens, and neutral impressions. RECOMMENDER_MODEL_STATE identifies the active offline model, and USER_RECOMMENDATIONS stores a member's compact result cache. TITLE_PROVIDER_IDENTITY maps provider identifiers; RECOMMENDATION_DISMISSAL and CATALOG_ISSUE store member actions. The audit retains actor IDs even when an account is deleted. AUTH_THROTTLE uses keyed hashes for short-lived request counters. Confirm how supplemental, associative, and operational tables count toward the course's 6–8 entity limit.
