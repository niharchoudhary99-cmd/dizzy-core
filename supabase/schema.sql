-- Dizzy's database, complete, for a Launchpad™ client's own Supabase project.
-- Safe to run again: every statement is idempotent. tools/clients/backend.py runs it at install and on every
-- release whose supabase/VERSION is newer than the one recorded in de.bot_state ('schema_version').
-- Matches Nihar's live project (mqqwotvrdzhrcrnkbfaf) as of 2026-12-05, except that the cron helpers read the
-- project's own URL from the Vault (de_project_url) instead of having it written in.

create extension if not exists pg_cron with schema pg_catalog;
create extension if not exists pg_net with schema extensions;
create extension if not exists supabase_vault cascade;

create schema if not exists de;
create schema if not exists de_private;
revoke all on schema de_private from public, anon, authenticated;
revoke all on schema de from public, anon, authenticated;
grant usage on schema de to service_role;

-- ---------- tables ----------
create table if not exists de_private.fn_keys (
  name text primary key,
  sha256 text not null,
  created_at timestamptz default now()
);

create table if not exists de.bot_state (k text primary key, v jsonb, at timestamptz default now());

create table if not exists de.chat (
  id bigserial primary key, at timestamptz default now(),
  dir text check (dir in ('in','out')), tg_message_id bigint, reply_to bigint,
  kind text default 'text', text text
);
create index if not exists chat_at on de.chat (at desc);
create index if not exists chat_msg on de.chat (tg_message_id);

create table if not exists de.inbox (
  id bigserial primary key, at timestamptz default now(), tg_message_id bigint,
  type text not null, text text, file_name text, file_size bigint, r2_key text,
  status text default 'new' check (status in ('new','pulled','processed','ignored','deferred')),
  pulled_at timestamptz, outcome text, closed_at timestamptz, defers int default 0
);

create table if not exists de.posts (
  id bigserial primary key, created_at timestamptz default now(), updated_at timestamptz default now(),
  platform text check (platform in ('instagram','youtube','email')),
  kind text check (kind in ('reel','trial_reel','carousel','story','short','long','newsletter')),
  status text default 'approved' check (status in ('draft','changes_requested','approved','processing','published',
    'scheduled_native','dry_run_ok','failed','cancelled')),
  scheduled_at timestamptz not null, caption text, media jsonb default '[]', options jsonb default '{}',
  dry_run boolean default false, idea_slug text, label text, container_id text, child_container_ids jsonb,
  platform_media_id text, permalink text, attempts int default 0, last_error text, next_check_at timestamptz,
  published_at timestamptz, alerted_at timestamptz, r2_cleaned boolean default false,
  processing_started_at timestamptz, tg_preview_message_id bigint, approved_at timestamptz,
  frames_published int default 0
);
create index if not exists posts_due_idx on de.posts (status, scheduled_at);

create table if not exists de.dm_rules (
  id bigserial primary key, media_id text, post_id bigint references de.posts(id), label text,
  keywords text[] default '{}', dm_text text not null, link_url text, link_title text default 'Open it here',
  public_replies text[] default '{}', follow_gate boolean default false, gate_text text, active boolean default true,
  starts_at timestamptz default now(), sent_count int default 0, created_at timestamptz default now(),
  trigger text default 'comment' check (trigger in ('comment','dm')), expires_at timestamptz
);

create table if not exists de.dm_log (
  comment_id text primary key, rule_id bigint references de.dm_rules(id), media_id text, from_id text,
  username text, comment text, status text default 'pending', error text, message_id text,
  replied_publicly boolean default false, at timestamptz default now(), updated_at timestamptz default now()
);
create index if not exists dm_log_from on de.dm_log (from_id, status);

create table if not exists de.edit_requests (
  id bigserial primary key, at timestamptz default now(),
  post_id bigint references de.posts(id) on delete cascade, note text,
  inbox_id bigint references de.inbox(id), status text default 'open' check (status in ('open','done'))
);

create table if not exists de.events (
  id bigserial primary key, at timestamptz default now(),
  post_id bigint references de.posts(id) on delete set null, level text default 'info', message text not null
);

create table if not exists de.idea_batches (
  id bigserial primary key, at timestamptz default now(), inbox_ids bigint[] default '{}', ideas jsonb not null,
  picks int[] default '{}', status text default 'open' check (status in ('open','picked','banked','done')),
  tg_message_id bigint
);

create table if not exists de.slots (
  id bigserial primary key, platform text, kind text, dow int[], at_ist time, active boolean default true
);

-- the edge functions talk to Postgres directly; nothing is exposed through the REST API
do $$ declare t text; begin
  foreach t in array array['bot_state','chat','inbox','posts','dm_rules','dm_log','edit_requests','events','idea_batches','slots'] loop
    execute format('alter table de.%I enable row level security', t);
  end loop;
end $$;

-- ---------- functions ----------
create or replace function de.touch() returns trigger language plpgsql as $f$
begin new.updated_at = now(); return new; end $f$;
drop trigger if exists posts_touch on de.posts;
create trigger posts_touch before update on de.posts for each row execute function de.touch();

create or replace function de.call_fn(p_fn text, p_mode text) returns bigint
language sql security definer set search_path to '' as $f$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'de_project_url') || '/functions/v1/' || p_fn,
    headers := jsonb_build_object('Content-Type','application/json',
      'x-de-key', (select decrypted_secret from vault.decrypted_secrets where name = 'de_cron_key')),
    body := jsonb_build_object('mode', p_mode),
    timeout_milliseconds := 55000);
$f$;

create or replace function de.call_publisher(p_mode text) returns bigint
language sql security definer set search_path to '' as $f$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'de_project_url') || '/functions/v1/de-publisher',
    headers := jsonb_build_object('Content-Type','application/json',
      'x-de-key', (select decrypted_secret from vault.decrypted_secrets where name = 'de_cron_key')),
    body := jsonb_build_object('mode', p_mode),
    timeout_milliseconds := 120000);
$f$;

create or replace function de.next_slot(p_platform text, p_kind text, p_after timestamptz) returns timestamptz
language plpgsql as $f$
declare d date := (greatest(now(), p_after) at time zone 'Asia/Kolkata')::date; s record; t timestamptz;
begin
  for i in 0..30 loop
    for s in select at_ist, dow from de.slots where active and platform = p_platform and kind = p_kind order by at_ist loop
      if s.dow is null or extract(dow from d + i)::int = any(s.dow) then
        t := ((d + i) + s.at_ist) at time zone 'Asia/Kolkata';
        if t > now() + interval '15 minutes' and t >= p_after and not exists (
          select 1 from de.posts where platform = p_platform and kind = p_kind and scheduled_at = t
            and status in ('approved','processing','published','scheduled_native')) then
          return t;
        end if;
      end if;
    end loop;
  end loop;
  return null;
end $f$;

create or replace function de.next_slot(p_platform text, p_kind text) returns timestamptz
language plpgsql as $f$
declare d date := (now() at time zone 'Asia/Kolkata')::date; s record; t timestamptz;
begin
  for i in 0..30 loop
    for s in select at_ist, dow from de.slots where active and platform = p_platform and kind = p_kind order by at_ist loop
      if s.dow is null or extract(dow from d + i)::int = any(s.dow) then
        t := ((d + i) + s.at_ist) at time zone 'Asia/Kolkata';
        if t > now() + interval '15 minutes' and not exists (
          select 1 from de.posts where platform = p_platform and kind = p_kind and scheduled_at = t
            and status in ('approved','processing','published','scheduled_native')) then
          return t;
        end if;
      end if;
    end loop;
  end loop;
  return null;
end $f$;

create or replace function de.slot_gaps(p_days integer)
returns table(platform text, kind text, slot_at timestamptz, filled boolean, post_id bigint)
language sql stable as $f$
  with d as (select ((now() at time zone 'Asia/Kolkata')::date + g) as day from generate_series(0, p_days - 1) g),
  s as (
    select sl.platform, sl.kind, ((d.day + sl.at_ist) at time zone 'Asia/Kolkata') as t
    from de.slots sl cross join d
    where sl.active and (sl.dow is null or extract(dow from d.day)::int = any(sl.dow))
  )
  select s.platform, s.kind, s.t, p.id is not null, p.id
  from s left join lateral (
    select id from de.posts p where p.platform = s.platform and p.kind = s.kind and p.scheduled_at = s.t
      and p.status in ('approved','processing','published','scheduled_native') limit 1) p on true
  where s.t > now()
  order by s.t
$f$;

create or replace function de.learn_stats(p_days integer default 7) returns jsonb language sql stable as $f$
with heads as (
  select p.* from de.posts p where p.options ? 'card'
    and (not p.options ? 'family' or p.options->>'family' = p.id::text)
),
per as (
  select 'this' k, now() - make_interval(days => p_days) a, now() b
  union all select 'prev', now() - make_interval(days => 2 * p_days), now() - make_interval(days => p_days)
),
score as (
  select per.k,
    count(h.id) filter (where h.approved_at >= per.a and h.approved_at < per.b and not h.options ? 'replaces') first_time,
    count(h.id) filter (where h.approved_at >= per.a and h.approved_at < per.b and h.options ? 'replaces') after_edit,
    count(h.id) filter (where h.status = 'cancelled' and exists (select 1 from de.events e where e.post_id = h.id
       and e.message = 'killed from Telegram' and e.at >= per.a and e.at < per.b)) killed,
    (select count(*) from de.edit_requests er where er.at >= per.a and er.at < per.b) edit_notes,
    (select count(distinct er.post_id) from de.edit_requests er where er.at >= per.a and er.at < per.b) edited
  from per left join heads h on true group by per.k, per.a, per.b
),
edits as (
  select er.at, er.post_id, p.kind, p.label,
    coalesce(er.note, c.text) note
  from de.edit_requests er join de.posts p on p.id = er.post_id
  left join de.inbox i on i.id = er.inbox_id
  left join lateral (select text from de.chat x where x.dir = 'in' and x.tg_message_id = i.tg_message_id order by x.id desc limit 1) c on true
  where er.at > now() - make_interval(days => p_days)
),
kills as (
  select c.at, c.text reason, k.text killed_msg from de.chat c
  join lateral (select text from de.chat x where x.tg_message_id = c.reply_to and x.dir = 'out' order by x.id desc limit 1) k on true
  where c.dir = 'in' and c.at > now() - make_interval(days => p_days) and k.text like '🗑%'
),
tests as (
  select (p.options->'resolved'->>'at') resolved_at, p.options->>'family' family, p.idea_slug, p.options->>'variant' variant,
    p.options->>'hook' hook, p.label, (p.options->'m24'->>'views')::int views,
    round((p.options->'m24'->>'ig_reels_avg_watch_time')::numeric / 1000, 1) avg_watch_s,
    (p.options->'m24'->>'shares')::int shares,
    (p.options->'resolved'->>'winner') = p.id::text winner
  from de.posts p where p.kind = 'trial_reel' and p.options ? 'resolved' and p.options ? 'm24'
    and (p.options->'resolved'->>'at')::timestamptz > now() - make_interval(days => p_days)
)
select jsonb_build_object(
  'score', (select jsonb_object_agg(k, jsonb_build_object('first_time', first_time, 'after_edit', after_edit, 'killed', killed, 'edit_notes', edit_notes, 'edited', edited)) from score),
  'edits', coalesce((select jsonb_agg(to_jsonb(edits) order by at) from edits), '[]'),
  'kill_reasons', coalesce((select jsonb_agg(to_jsonb(kills) order by at) from kills), '[]'),
  'hook_tests', coalesce((select jsonb_agg(to_jsonb(tests) order by family, variant) from tests), '[]'))
$f$;

create or replace function public.de_check_key(p_hash text) returns boolean
language sql security definer set search_path to '' as $f$
  select exists(select 1 from de_private.fn_keys where sha256 = p_hash) $f$;

create or replace function public.de_get_secret(p_name text) returns text
language sql security definer set search_path to '' as $f$
  select decrypted_secret from vault.decrypted_secrets where name = 'de_' || p_name limit 1
$f$;

create or replace function public.de_set_secret(p_name text, p_value text) returns void
language plpgsql security definer set search_path to '' as $f$
declare sid uuid;
begin
  if p_name not in ('meta_page_token','r2','telegram_token','telegram_chat_id','telegram_webhook_secret','ghl','routine',
                    'google','gemini','youtube','epidemic','meta_ads','razorpay') then
    raise exception 'secret name not allowed';
  end if;
  select id into sid from vault.secrets where name = 'de_' || p_name;
  if sid is null then perform vault.create_secret(p_value, 'de_' || p_name);
  else perform vault.update_secret(sid, p_value); end if;
end $f$;

revoke all on function public.de_check_key(text), public.de_get_secret(text), public.de_set_secret(text, text)
  from public, anon, authenticated;
grant execute on function public.de_check_key(text), public.de_get_secret(text), public.de_set_secret(text, text)
  to service_role;

-- ---------- default posting slots (India time), only on a fresh install ----------
insert into de.slots (platform, kind, dow, at_ist, active)
select * from (values
  ('email','newsletter','{1,2,4,6}'::int[],'08:00'::time,true),
  ('instagram','carousel',null,'17:00',true),
  ('instagram','reel',null,'09:00',true), ('instagram','reel',null,'13:00',true), ('instagram','reel',null,'19:30',true),
  ('instagram','story','{1,3,5}','18:30',true),
  ('instagram','trial_reel',null,'08:00',true), ('instagram','trial_reel',null,'10:00',true),
  ('instagram','trial_reel',null,'11:30',true), ('instagram','trial_reel',null,'14:00',true),
  ('instagram','trial_reel',null,'15:30',true), ('instagram','trial_reel',null,'17:00',true),
  ('instagram','trial_reel',null,'18:30',true), ('instagram','trial_reel',null,'21:00',true),
  ('instagram','trial_reel',null,'22:30',true),
  ('youtube','long','{2,4,6}','18:00',true),
  ('youtube','short',null,'11:00',true), ('youtube','short',null,'16:00',true), ('youtube','short',null,'20:00',true)
) v(platform, kind, dow, at_ist, active)
where not exists (select 1 from de.slots);

-- ---------- schedules (re-created on every run so a release can change them) ----------
do $$ begin
  perform cron.unschedule(jobname) from cron.job
   where jobname in ('de-daily-digest','de-dispatch-tick','de-dm-tick','de-publisher-tick','de-trials-hourly');
end $$;
select cron.schedule('de-publisher-tick', '*/2 * * * *', $$select de.call_publisher('tick')$$);
select cron.schedule('de-dispatch-tick', '*/5 * * * *', $$select de.call_fn('de-dispatch','tick')$$);
select cron.schedule('de-trials-hourly', '7 * * * *', $$select de.call_publisher('trials')$$);
select cron.schedule('de-daily-digest', '30 15 * * *', $$select de.call_publisher('digest')$$);
-- comment-to-DM through Dizzy's own Meta app only; a CoolMerry install runs it as a CoolMerry workflow instead
-- (backend.py removes this job when the install's publisher is coolmerry)
select cron.schedule('de-dm-tick', '* * * * *', $$select de.call_fn('de-dm','tick')$$);
