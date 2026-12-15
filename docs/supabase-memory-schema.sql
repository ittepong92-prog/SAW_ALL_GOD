create table if not exists public.saw_memory_vaults (
  vault_id uuid primary key,
  updated_at bigint not null check (updated_at >= 0),
  record jsonb not null
);

alter table public.saw_memory_vaults enable row level security;
revoke all on table public.saw_memory_vaults from anon, authenticated;
grant all on table public.saw_memory_vaults to service_role;
