-- Calibration collection metadata for reproducible prompt-family splits.
-- Safe to run repeatedly.

alter table public.evaluation_traces
  add column if not exists group_id text;

alter table public.evaluation_traces
  add column if not exists evaluation_context jsonb not null default '{}'::jsonb;

create index if not exists idx_evaluation_traces_group_id
  on public.evaluation_traces(group_id);

-- Existing RLS and backend-only service-role access are unchanged.
