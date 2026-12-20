-- Run once in a new Supabase project using SQL Editor. Re-running is safe.
-- Auth signup must ALSO be disabled in Authentication > Providers > Email.
begin;
create schema if not exists review_private;
revoke all on schema review_private from public,anon;
grant usage on schema review_private to authenticated,service_role;
create table if not exists public.datasets (
  id text primary key,
  title text not null,
  source_sha256 text not null,
  question_count integer not null check(question_count>0),
  created_at timestamptz not null default now()
);
create table if not exists public.profiles (
  id uuid primary key references auth.users(id),
  display_name text not null check(length(display_name) between 1 and 100),
  role text not null default 'doctor' check(role in ('doctor','admin')),
  active boolean not null default true
);
create table if not exists public.questions (
  dataset_id text not null references public.datasets(id),
  question_id text not null,
  review_id text not null,
  task_code text not null check(task_code in ('IMI','ASI','AFU','AS','LL','LFD')),
  image_path text not null,
  content jsonb not null,
  primary key(dataset_id,question_id),
  unique(dataset_id,review_id),
  check(content ?& array['question_en','question_zh','options_en','options_zh','answer']),
  check(content->'options_en' ? (content->>'answer'))
);
create index if not exists questions_image on public.questions(image_path);
create table if not exists public.assignments (
  doctor_id uuid not null references public.profiles(id),
  dataset_id text not null references public.datasets(id),
  task_codes text[] not null default array['IMI','ASI','AFU','AS','LL','LFD'],
  primary key(doctor_id,dataset_id),
  check(cardinality(task_codes)>0 and task_codes <@ array['IMI','ASI','AFU','AS','LL','LFD'])
);
-- NULL preserves the original task-wide assignment. An empty list grants no questions.
alter table public.assignments add column if not exists question_ids text[];
create table if not exists public.reviews (
  doctor_id uuid not null references public.profiles(id),
  dataset_id text not null,
  question_id text not null,
  payload jsonb not null,
  status text not null check(status in ('draft','submitted')),
  revision integer not null check(revision>0),
  updated_at timestamptz not null default now(),
  primary key(doctor_id,dataset_id,question_id),
  foreign key(dataset_id,question_id) references public.questions(dataset_id,question_id)
);
create table if not exists public.review_history (
  id bigint generated always as identity primary key,
  doctor_id uuid not null,
  dataset_id text not null,
  question_id text not null,
  payload jsonb not null,
  status text not null,
  revision integer not null,
  saved_at timestamptz not null default now(),
  unique(doctor_id,dataset_id,question_id,revision)
);

create or replace function review_private.is_active_doctor() returns boolean language sql stable security definer
set search_path = '' as $$ select exists(select 1 from public.profiles where id=(select auth.uid()) and active); $$;
create or replace function review_private.is_review_admin() returns boolean language sql stable security definer
set search_path = '' as $$ select exists(select 1 from public.profiles where id=(select auth.uid()) and active and role='admin'); $$;
create or replace function review_private.can_review(p_dataset text,p_task text) returns boolean language sql stable security definer
set search_path = '' as $$
  select review_private.is_active_doctor() and (review_private.is_review_admin() or exists(
    select 1 from public.assignments where doctor_id=(select auth.uid()) and dataset_id=p_dataset and p_task=any(task_codes)
  ));
$$;
revoke all on function review_private.is_active_doctor(),review_private.is_review_admin(),review_private.can_review(text,text) from public;
grant execute on function review_private.is_active_doctor(),review_private.is_review_admin(),review_private.can_review(text,text) to authenticated;

create or replace function review_private.can_review_question(p_dataset text,p_task text,p_question text)
returns boolean language sql stable security invoker set search_path = '' as $$
  select review_private.is_review_admin() or (review_private.is_active_doctor() and exists(
    select 1 from public.assignments a
    where a.doctor_id=(select auth.uid()) and a.dataset_id=p_dataset
      and p_task=any(a.task_codes)
      and (a.question_ids is null or p_question=any(a.question_ids))
  ));
$$;
revoke all on function review_private.can_review_question(text,text,text) from public,anon;
grant execute on function review_private.can_review_question(text,text,text) to authenticated;

alter table public.datasets enable row level security;
alter table public.profiles enable row level security;
alter table public.questions enable row level security;
alter table public.assignments enable row level security;
alter table public.reviews enable row level security;
alter table public.review_history enable row level security;
revoke all on public.datasets,public.profiles,public.questions,public.assignments,public.reviews,public.review_history from anon,authenticated;
grant select on public.datasets,public.profiles,public.questions,public.assignments,public.reviews,public.review_history to authenticated;
grant all on public.datasets,public.profiles,public.questions,public.assignments,public.reviews,public.review_history to service_role;
grant usage,select on sequence public.review_history_id_seq to service_role;

drop policy if exists profiles_read on public.profiles;
create policy profiles_read on public.profiles for select to authenticated using (
  review_private.is_review_admin() or (id=(select auth.uid()) and active)
);
drop policy if exists datasets_read on public.datasets;
create policy datasets_read on public.datasets for select to authenticated using (
  review_private.is_review_admin() or (review_private.is_active_doctor() and exists(select 1 from public.assignments a where a.dataset_id=datasets.id and a.doctor_id=(select auth.uid())))
);
drop policy if exists questions_read on public.questions;
create policy questions_read on public.questions for select to authenticated using (review_private.can_review_question(dataset_id,task_code,question_id));
drop policy if exists assignments_read on public.assignments;
create policy assignments_read on public.assignments for select to authenticated using (
  review_private.is_review_admin() or (review_private.is_active_doctor() and doctor_id=(select auth.uid()))
);
drop policy if exists reviews_read on public.reviews;
create policy reviews_read on public.reviews for select to authenticated using (
  review_private.is_review_admin() or (review_private.is_active_doctor() and doctor_id=(select auth.uid()))
);
drop policy if exists history_read on public.review_history;
create policy history_read on public.review_history for select to authenticated using (review_private.is_review_admin());

create index if not exists assignments_dataset_idx on public.assignments(dataset_id);
create index if not exists reviews_dataset_question_idx on public.reviews(dataset_id,question_id);
create index if not exists review_history_dataset_idx on public.review_history(dataset_id);

-- A single authenticated RPC owns all writes. Caller cannot supply doctor_id,
-- revision, timestamps, or modify someone else's record. History is append-only.
create or replace function review_private.save_review(p_dataset_id text,p_question_id text,p_payload jsonb,p_status text,p_expected_revision integer)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  q public.questions;
  r public.reviews;
  key text;
  allowed jsonb := '{"image_quality":["clear","limited","unusable"],"answer_assessment":["correct","incorrect","uncertain"],"question_quality":["clear","needs_edit","invalid"],"task_match":["match","mismatch","uncertain"],"laterality":["consistent","inconsistent","na","uncertain"],"translation":["consistent","needs_edit","uncertain"],"verdict":["accept","revise","exclude","uncertain"]}'::jsonb;
  uid uuid := auth.uid();
begin
  if uid is null or not review_private.is_active_doctor() then raise exception 'ACCOUNT_INACTIVE' using errcode='42501'; end if;
  select * into q from public.questions where dataset_id=p_dataset_id and question_id=p_question_id;
  if not found or not review_private.can_review_question(q.dataset_id,q.task_code,q.question_id) then raise exception 'QUESTION_NOT_ASSIGNED' using errcode='42501'; end if;
  if p_status is null or p_status not in ('draft','submitted') or p_expected_revision is null or p_expected_revision<0
     or p_payload is null or jsonb_typeof(p_payload)<>'object' then raise exception 'INVALID_PAYLOAD'; end if;
  if exists(select 1 from jsonb_object_keys(p_payload) k where not (allowed ? k or k in ('notes','suggested_answer'))) then raise exception 'UNKNOWN_FIELD'; end if;
  for key in select jsonb_object_keys(allowed) loop
    if p_payload ? key and (jsonb_typeof(p_payload->key)<>'string' or ((p_payload->>key)<>'' and not (allowed->key ? (p_payload->>key)))) then raise exception 'INVALID_FIELD: %',key; end if;
    if p_status='submitted' and key='answer_assessment' and coalesce(p_payload->>key,'')='' then raise exception 'REQUIRED_FIELD: %',key; end if;
  end loop;
  -- Only answer_assessment is required. Optional legacy fields remain readable and
  -- accepted for older open browser tabs; never invent values for removed fields.
  if p_payload ? 'notes' and (jsonb_typeof(p_payload->'notes')<>'string' or length(p_payload->>'notes')>6000) then raise exception 'INVALID_NOTES'; end if;
  if p_payload ? 'suggested_answer' and jsonb_typeof(p_payload->'suggested_answer')<>'string' then raise exception 'INVALID_ANSWER'; end if;
  if (p_payload->>'suggested_answer') not in ('','uncertain') and not (q.content->'options_en' ? (p_payload->>'suggested_answer')) then raise exception 'INVALID_ANSWER'; end if;
  if p_expected_revision=0 then
    begin
      insert into public.reviews(doctor_id,dataset_id,question_id,payload,status,revision)
        values(uid,p_dataset_id,p_question_id,p_payload,p_status,1) returning * into r;
    exception when unique_violation then raise exception 'REVIEW_CONFLICT' using errcode='40001'; end;
  else
    update public.reviews set payload=p_payload,status=p_status,revision=revision+1,updated_at=now()
      where doctor_id=uid and dataset_id=p_dataset_id and question_id=p_question_id and revision=p_expected_revision returning * into r;
    if not found then raise exception 'REVIEW_CONFLICT' using errcode='40001'; end if;
  end if;
  insert into public.review_history(doctor_id,dataset_id,question_id,payload,status,revision)
    values(r.doctor_id,r.dataset_id,r.question_id,r.payload,r.status,r.revision);
  return to_jsonb(r);
end;
$$;
revoke all on function review_private.save_review(text,text,jsonb,text,integer) from public,anon;
grant execute on function review_private.save_review(text,text,jsonb,text,integer) to authenticated;
create or replace function public.save_review(p_dataset_id text,p_question_id text,p_payload jsonb,p_status text,p_expected_revision integer)
returns jsonb language sql security invoker set search_path = '' as $$
  select review_private.save_review(p_dataset_id,p_question_id,p_payload,p_status,p_expected_revision);
$$;
revoke all on function public.save_review(text,text,jsonb,text,integer) from public,anon;
grant execute on function public.save_review(text,text,jsonb,text,integer) to authenticated;

insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values ('brain-review-private','brain-review-private',false,10485760,array['image/png'])
on conflict(id) do update set public=false;
drop policy if exists brain_review_image_read on storage.objects;
create policy brain_review_image_read on storage.objects for select to authenticated using (
  bucket_id='brain-review-private' and exists(select 1 from public.questions q where q.image_path=name and review_private.can_review_question(q.dataset_id,q.task_code,q.question_id))
);
-- Images/dataset import and account provisioning use server-only service_role.
-- Neither anon nor authenticated has INSERT/UPDATE/DELETE policies on storage.
commit;
