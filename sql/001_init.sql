-- V1 full schema migration
-- Covers all core entities: ideas, idea_research, offers, experiments,
-- assets, human_reviews, judgments, metrics

create extension if not exists pgcrypto;

-- ============================================================
-- HELPER: updated_at trigger function
-- ============================================================
create or replace function update_updated_at_column()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

-- ============================================================
-- IDEAS
-- Statuses drive the main workflow state machine.
-- ============================================================
create table if not exists ideas (
  id               uuid        primary key default gen_random_uuid(),
  title            text        not null,
  raw_description  text        not null default '',
  source           text        not null default 'manual',
  status           text        not null default 'new',
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint ideas_status_check check (
    status in (
      'new',
      'researching',
      'generating_offer',
      'generating_assets',
      'ready_for_review',
      'reviewed',
      'archived',
      'failed'
    )
  )
);

create or replace trigger ideas_updated_at
  before update on ideas
  for each row execute function update_updated_at_column();

-- ============================================================
-- IDEA RESEARCH
-- One record per research run. Stores structured fields and
-- the raw model output for auditability.
-- ============================================================
create table if not exists idea_research (
  id               uuid        primary key default gen_random_uuid(),
  idea_id          uuid        not null references ideas(id) on delete cascade,
  audience         text        not null,
  pain_points      jsonb       not null default '[]',
  alternatives     jsonb       not null default '[]',
  buying_triggers  jsonb       not null default '[]',
  risks            jsonb       not null default '[]',
  evidence_summary text        not null,
  raw_output       jsonb,
  created_at       timestamptz not null default now()
);

create index if not exists idx_idea_research_idea_id on idea_research(idea_id);

-- ============================================================
-- OFFERS
-- One narrow offer per validation cycle. Status tracks
-- whether the offer has been approved or retired.
-- ============================================================
create table if not exists offers (
  id                   uuid        primary key default gen_random_uuid(),
  idea_id              uuid        not null references ideas(id) on delete cascade,
  research_id          uuid        references idea_research(id),
  audience_segment     text        not null,
  pain_point           text        not null,
  offer_type           text        not null,
  headline             text        not null,
  subheadline          text,
  cta                  text        not null,
  price_gbp            integer,
  manual_delivery_plan text        not null,
  status               text        not null default 'draft',
  raw_output           jsonb,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now(),
  constraint offers_status_check check (
    status in ('draft', 'approved', 'retired')
  )
);

create index if not exists idx_offers_idea_id on offers(idea_id);

create or replace trigger offers_updated_at
  before update on offers
  for each row execute function update_updated_at_column();

-- ============================================================
-- EXPERIMENTS
-- Tracks validation runs tied to an offer. Optional in V1
-- but included so metrics have a home.
-- ============================================================
create table if not exists experiments (
  id          uuid        primary key default gen_random_uuid(),
  idea_id     uuid        not null references ideas(id) on delete cascade,
  offer_id    uuid        references offers(id),
  name        text        not null,
  hypothesis  text        not null,
  status      text        not null default 'draft',
  started_at  timestamptz,
  ended_at    timestamptz,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint experiments_status_check check (
    status in ('draft', 'active', 'complete', 'cancelled')
  )
);

create index if not exists idx_experiments_idea_id on experiments(idea_id);

create or replace trigger experiments_updated_at
  before update on experiments
  for each row execute function update_updated_at_column();

-- ============================================================
-- ASSETS
-- One row per discrete asset. asset_type determines the
-- shape of the content JSONB. All public-facing assets need
-- a human_review record before use.
-- ============================================================
create table if not exists assets (
  id          uuid        primary key default gen_random_uuid(),
  idea_id     uuid        not null references ideas(id) on delete cascade,
  offer_id    uuid        references offers(id),
  asset_type  text        not null,
  content     jsonb       not null,
  status      text        not null default 'pending',
  raw_output  jsonb,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint assets_status_check check (
    status in ('pending', 'approved', 'rejected')
  ),
  constraint assets_type_check check (
    asset_type in (
      'landing_page',
      'outreach_message',
      'faq_item',
      'survey_question'
    )
  )
);

create index if not exists idx_assets_idea_id  on assets(idea_id);
create index if not exists idx_assets_status   on assets(status);

create or replace trigger assets_updated_at
  before update on assets
  for each row execute function update_updated_at_column();

-- ============================================================
-- HUMAN REVIEWS
-- One review record per asset. The operator approves or
-- rejects before any asset is used externally.
-- ============================================================
create table if not exists human_reviews (
  id             uuid        primary key default gen_random_uuid(),
  asset_id       uuid        not null references assets(id) on delete cascade,
  reviewer_notes text,
  status         text        not null default 'pending',
  decided_at     timestamptz,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  constraint human_reviews_status_check check (
    status in ('pending', 'approved', 'rejected')
  )
);

create index if not exists idx_human_reviews_asset_id on human_reviews(asset_id);
create index if not exists idx_human_reviews_status   on human_reviews(status);

create or replace trigger human_reviews_updated_at
  before update on human_reviews
  for each row execute function update_updated_at_column();

-- ============================================================
-- JUDGMENTS
-- AI-generated verdict on the idea. Verdict must be one of
-- the three canonical values aligned with the JSON schema.
-- ============================================================
create table if not exists judgments (
  id          uuid        primary key default gen_random_uuid(),
  idea_id     uuid        not null references ideas(id) on delete cascade,
  verdict     text        not null,
  confidence  numeric,
  rationale   text        not null,
  evidence    jsonb       not null default '[]',
  raw_output  jsonb,
  created_at  timestamptz not null default now(),
  constraint judgments_verdict_check check (
    verdict in ('kill', 'iterate', 'continue')
  )
);

create index if not exists idx_judgments_idea_id on judgments(idea_id);

-- ============================================================
-- METRICS
-- Lightweight key/value metric rows. Attached to an idea and
-- optionally to a specific experiment.
-- ============================================================
create table if not exists metrics (
  id             uuid        primary key default gen_random_uuid(),
  idea_id        uuid        not null references ideas(id) on delete cascade,
  experiment_id  uuid        references experiments(id),
  metric_name    text        not null,
  value          numeric     not null,
  recorded_at    timestamptz not null default now()
);

create index if not exists idx_metrics_idea_id       on metrics(idea_id);
create index if not exists idx_metrics_experiment_id on metrics(experiment_id);
