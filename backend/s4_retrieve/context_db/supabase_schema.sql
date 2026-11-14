-- ④ 맥락 검색용 항목 표 (사례 카드 / 표현 사전 / 기념일 달력)
-- Supabase 대시보드 → SQL Editor 에 통째로 붙여 넣고 Run 하면 된다. 여러 번 실행해도 안전하다.
--
-- data 열에는 기존 entries/*.json 의 항목 하나를 그대로(한글 키 포함) 넣는다.
--   kind = 'case'     → cases_marketing.json 의 항목   (사례명, 문제요소, 설명, 카테고리, 기념일, ...)
--   kind = 'lexicon'  → lexicon_*.json 의 항목        (표현, 카테고리, 의미, 변형, 중의적, ...)
--   kind = 'calendar' → calendar.json 의 항목         (날짜, 이름, 카테고리, 국가, 설명)
-- 항목을 추가하려면 Table Editor 에서 행을 추가하고 data 에 JSON 을 붙여 넣으면 된다.
-- 지우지 말고 enabled 를 false 로 바꾸면 검색에서만 빠진다.

create table if not exists public.context_entries (
  id         bigint generated always as identity primary key,
  kind       text    not null check (kind in ('case', 'lexicon', 'calendar')),
  key        text    not null unique,          -- 같은 항목을 다시 올릴 때 덮어쓰기 위한 이름
  data       jsonb   not null,
  enabled    boolean not null default true,
  updated_at timestamptz not null default now()
);

create or replace function public.touch_updated_at() returns trigger as $$
begin new.updated_at = now(); return new; end; $$ language plpgsql;

drop trigger if exists context_entries_touch on public.context_entries;
create trigger context_entries_touch before update on public.context_entries
  for each row execute function public.touch_updated_at();

-- 읽기 전용 공개 키(anon)로는 켜져 있는 항목만 읽을 수 있고, 쓰기는 막는다.
-- 쓰기는 대시보드나 service_role 키(서버 비밀 키, 절대 커밋 금지)로만 한다.
alter table public.context_entries enable row level security;
drop policy if exists "read enabled entries" on public.context_entries;
create policy "read enabled entries" on public.context_entries
  for select to anon using (enabled);
