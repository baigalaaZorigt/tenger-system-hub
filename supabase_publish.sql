-- =========================================================
-- supabase_publish.sql
-- Постыг Facebook-т нийтэлсэн гэж тэмдэглэхэд хэрэгтэй өөрчлөлт:
--   • status баганад зөвхөн draft / ready / approved / rejected / published утга зөвшөөрнө
--   • fb_post_id, published_at, poster_id гэсэн шинэ баганууд
--   • "draft\n" гэх мэт илүү зай, мөр шилжилттэй төлөвийг цэвэрлэнэ
-- Supabase → SQL Editor дээр бүхэлд нь хуулж "Run" дарна.
-- Хэдэн ч удаа ажиллуулж болно. Одоо байгаа постууд устахгүй.
-- =========================================================

-- 1. Багана нэмэх (байгаа бол алгасна)
alter table public.content_drafts
  add column if not exists status       text not null default 'draft',  -- draft / ready / approved / rejected / published
  add column if not exists fb_post_id   text,         -- Facebook дээрх постын дугаар, жишээ: 1234567890_9876543210
  add column if not exists published_at timestamptz,  -- нийтэлсэн огноо, цаг
  add column if not exists poster_id    text;         -- нэг постерын слайдууд ижил poster_id-тай байна

-- Нэг постерын слайдуудыг хурдан олох
create index if not exists content_drafts_poster_id_idx on public.content_drafts (poster_id);

-- Төлөвийн урд, хойно илүү зай/мөр шилжилт ("draft\n") байвал арилгаж, жижиг үсэг болгоно.
-- Үгүй бол доорх хязгаарлалт эдгээр мөрийг "буруу утга" гэж үзээд алдаа өгнө.
update public.content_drafts
  set status = lower(btrim(status, E' \t\r\n'))
  where status is distinct from lower(btrim(status, E' \t\r\n'));

-- 2. status-д зөвхөн зөвшөөрөгдсөн утга орно.
--    Өмнө нь status-д тавьсан хязгаарлалт байвал (ямар ч нэртэй) эхлээд устгана.
do $$
declare c record;
begin
  for c in
    select con.conname
    from pg_constraint con
    join pg_attribute att on att.attrelid = con.conrelid and att.attnum = any (con.conkey)
    where con.conrelid = 'public.content_drafts'::regclass
      and con.contype = 'c'
      and att.attname = 'status'
  loop
    execute format('alter table public.content_drafts drop constraint %I', c.conname);
  end loop;
end $$;

alter table public.content_drafts
  add constraint content_drafts_status_check
  check (status in ('draft', 'ready', 'approved', 'rejected', 'published'));

-- Анхаар: fb_post_id-д unique хязгаарлалт тавихгүй — нэг постерын бүх слайд
-- Facebook дээрх нэг постын дугаартай байдаг.

-- Самбар шинэ багануудыг шууд таньдаг болгох
notify pgrst, 'reload schema';
