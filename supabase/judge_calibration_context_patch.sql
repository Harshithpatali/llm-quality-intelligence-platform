-- Add the evidence packet required for meaningful blind human calibration.
alter table public.judge_calibration_items
  add column if not exists evidence_context jsonb not null default '{}'::jsonb;

alter table public.judge_calibration_items
  add column if not exists dimension_names jsonb not null default '[]'::jsonb;
