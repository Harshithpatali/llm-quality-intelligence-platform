-- Judge calibration dataset: independent blind reviews and adjudication.
-- Apply after quality_operations_v2.sql and quality_operations_v2_patch.sql.

create table if not exists public.judge_calibration_datasets (
  dataset_id uuid primary key,
  dataset_name text not null,
  version integer not null check (version > 0),
  split_seed integer not null,
  validation_fraction numeric not null check (validation_fraction >= 0.5 and validation_fraction <= 0.9),
  status text not null default 'collecting'
    check (status in ('collecting','frozen','evaluated','retired')),
  manifest_json jsonb not null default '{}'::jsonb,
  created_by text not null,
  created_at timestamptz not null default now(),
  frozen_at timestamptz,
  unique(dataset_name, version)
);

create table if not exists public.judge_calibration_items (
  item_id uuid primary key,
  dataset_id uuid not null references public.judge_calibration_datasets(dataset_id) on delete cascade,
  trace_id uuid not null references public.evaluation_traces(trace_id) on delete restrict,
  case_id text not null,
  group_id text not null,
  category text not null,
  split text not null check (split in ('validation','holdout')),
  prompt text not null,
  response text not null,
  judge_decision text not null check (judge_decision in ('fail','review','pass')),
  judge_score numeric not null check (judge_score >= 0 and judge_score <= 1),
  judge_dimensions jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique(dataset_id, trace_id)
);

create index if not exists idx_judge_calibration_items_split
  on public.judge_calibration_items(dataset_id, split, category);

create table if not exists public.judge_calibration_reviews (
  review_id uuid primary key,
  item_id uuid not null references public.judge_calibration_items(item_id) on delete cascade,
  reviewer_id text not null,
  decision text not null check (decision in ('fail','review','pass')),
  dimension_labels jsonb not null default '{}'::jsonb,
  evidence text not null check (length(trim(evidence)) >= 8),
  confidence integer not null check (confidence between 1 and 5),
  created_at timestamptz not null default now(),
  unique(item_id, reviewer_id)
);

create index if not exists idx_judge_calibration_reviews_item
  on public.judge_calibration_reviews(item_id, created_at);

create table if not exists public.judge_calibration_adjudications (
  item_id uuid primary key references public.judge_calibration_items(item_id) on delete cascade,
  adjudicator_id text not null,
  decision text not null check (decision in ('fail','review','pass')),
  dimension_labels jsonb not null default '{}'::jsonb,
  evidence text not null check (length(trim(evidence)) >= 8),
  created_at timestamptz not null default now()
);

alter table public.judge_calibration_datasets enable row level security;
alter table public.judge_calibration_items enable row level security;
alter table public.judge_calibration_reviews enable row level security;
alter table public.judge_calibration_adjudications enable row level security;

-- Access is backend-only through the Supabase service role. Never expose the
-- service-role key to Streamlit or browser clients.


-- Enforce a maximum of two distinct reviewers even under concurrent requests.
create or replace function public.enforce_two_calibration_reviews()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
declare
  existing_count integer;
begin
  perform pg_advisory_xact_lock(hashtextextended(new.item_id::text, 0));
  select count(*) into existing_count
  from public.judge_calibration_reviews
  where item_id = new.item_id;
  if existing_count >= 2 then
    raise exception 'Two independent reviews already exist for this calibration item';
  end if;
  return new;
end;
$$;

drop trigger if exists trg_enforce_two_calibration_reviews
  on public.judge_calibration_reviews;

create trigger trg_enforce_two_calibration_reviews
before insert on public.judge_calibration_reviews
for each row execute function public.enforce_two_calibration_reviews();


-- Explicitly keep all calibration data backend-only.
revoke all on public.judge_calibration_datasets,
  public.judge_calibration_items,
  public.judge_calibration_reviews,
  public.judge_calibration_adjudications
  from anon, authenticated;

grant select, insert, update, delete on public.judge_calibration_datasets,
  public.judge_calibration_items,
  public.judge_calibration_reviews,
  public.judge_calibration_adjudications
  to service_role;

revoke all on function public.enforce_two_calibration_reviews()
  from public, anon, authenticated;
grant execute on function public.enforce_two_calibration_reviews()
  to service_role;
