-- V.E.N.O.M. Supabase/Postgres schema (DO NOT apply to production without approval).
-- Table names mirror the SQLite store 1:1 so the DB layer can be swapped.
-- JARVIS merge: if JARVIS already has auth/users and memory tables, do NOT
-- create duplicates — map venom_memory onto the existing memory table and
-- keep JARVIS auth (see MERGE_GUIDE.md). Only create tables JARVIS lacks.
create table if not exists venom_providers (
  id text primary key, name text not null, kind text not null,
  base_url text not null, model_id text not null default '',
  enabled boolean not null default true, is_primary boolean not null default false,
  fallback_order int not null default 99, temperature real not null default 0.7,
  max_tokens int not null default 1024, timeout_s real not null default 60,
  retries int not null default 1, health text not null default 'unknown',
  last_latency_ms int, last_error text not null default '',
  last_tested_at double precision, created_at double precision not null);
create table if not exists venom_provider_keys (
  id text primary key, provider_id text not null references venom_providers(id),
  label text not null default '', encrypted_key text not null,
  masked text not null default '', enabled boolean not null default true,
  created_at double precision not null);
create table if not exists venom_voice_profiles (
  id text primary key, name text not null, provider text not null,
  voice_name text not null default '', language text not null default 'en',
  speed real not null default 1.0, pitch real not null default 1.0,
  stability real not null default 0.5, emotion text not null default 'neutral',
  endpoint text not null default '', encrypted_key text not null default '',
  masked text not null default '', is_default boolean not null default false,
  created_at double precision not null);
create table if not exists venom_agents (
  id text primary key, name text not null, instructions text not null default '',
  provider_id text, model_id text not null default '', voice_profile_id text,
  tools text not null default '[]', permissions text not null default '{}',
  enabled boolean not null default true);
create table if not exists venom_memory (
  id text primary key, kind text not null default 'fact', title text not null,
  content text not null default '', tags text not null default '',
  created_at double precision not null, updated_at double precision not null);
create table if not exists venom_tasks (
  id text primary key, title text not null, action text not null default 'reminder',
  payload text not null default '{}', due_at double precision,
  interval_minutes int, status text not null default 'pending',
  last_run_at double precision, last_result text not null default '',
  run_count int not null default 0, created_at double precision not null);
create table if not exists venom_devices (
  id text primary key, name text not null, platform text not null default '',
  token_hash text not null, last_seen_at double precision,
  created_at double precision not null);
create table if not exists venom_device_tasks (
  id text primary key, device_id text not null, action text not null,
  params text not null default '{}', category text not null default 'safe',
  status text not null default 'queued', result text not null default '',
  created_at double precision not null, updated_at double precision not null);
-- Enable RLS and add owner-only policies before exposing via PostgREST.
alter table venom_memory enable row level security;
alter table venom_providers enable row level security;
alter table venom_provider_keys enable row level security;
