-- Get The A : VI — points, classement par liste, synchronisation des élèves (2026-12-24)
-- À coller dans Supabase > SQL Editor > New query, puis Run. Peut être relancé sans risque.
-- __JETON__ est remplacé par le vrai jeton dans la copie remplie (jamais commitée : ce dépôt
-- est public). Le même jeton est dans Evaluator.py (JETON_SYNC_VERBQUEST).

-- 1. Élèves partis : masqués (actif = false) mais jamais supprimés -- leur score est conservé.
alter table public.joueurs add column if not exists actif boolean not null default true;

-- 2. Points acquis avec l'ancien système (avant ce script) : conservés une fois pour toutes.
do $$
begin
  if not exists (select 1 from information_schema.columns
                 where table_schema = 'public' and table_name = 'joueurs' and column_name = 'score_ancien') then
    alter table public.joueurs add column score_ancien integer not null default 0;
    update public.joueurs set score_ancien = coalesce(score, 0);
  end if;
end $$;

-- 3. Une ligne par partie terminée. `liste` = bases verbales du lien, triées ("do,go,take").
do $$
declare t text;
begin
  select format_type(atttypid, atttypmod) into t from pg_attribute
   where attrelid = 'public.joueurs'::regclass and attname = 'id';
  execute format($f$
    create table if not exists public.parties (
      id bigserial primary key,
      joueur_id %s not null references public.joueurs(id) on delete cascade,
      liste text not null,
      points integer not null,
      verbes integer not null,
      duree_s integer,
      difficulte text,
      erreurs integer,
      cree_le timestamptz not null default now()
    )$f$, t);
end $$;
create index if not exists parties_joueur_liste on public.parties (joueur_id, liste);
create index if not exists parties_liste on public.parties (liste);
alter table public.parties enable row level security;  -- aucune policy : accès via les fonctions uniquement

-- 4. Jeton privé de synchronisation (illisible avec la clé publique du jeu).
create table if not exists public.config_privee (cle text primary key, valeur text not null);
alter table public.config_privee enable row level security;
revoke all on public.config_privee from anon, authenticated;
insert into public.config_privee values ('jeton_sync', '__JETON__')
  on conflict (cle) do update set valeur = excluded.valeur;

-- 5. Enregistre une partie. Score du joueur = anciens points + MEILLEURE partie de chaque liste
--    (rejouer une liste permet de s'améliorer, pas d'accumuler).
create or replace function public.enregistrer_partie(
  p_joueur public.joueurs.id%type, p_liste text, p_points integer, p_verbes integer,
  p_duree integer, p_difficulte text, p_erreurs integer)
returns integer language plpgsql security definer set search_path = public as $$
declare v_score integer;
begin
  if p_points < 0 or p_points > 3000 or p_verbes < 0 or p_verbes > 60
     or length(coalesce(p_liste, '')) = 0 or length(p_liste) > 2000 then
    raise exception 'valeurs hors limites';
  end if;
  if not exists (select 1 from joueurs where id = p_joueur and actif) then
    raise exception 'joueur inconnu';
  end if;
  if exists (select 1 from parties where joueur_id = p_joueur and cree_le > now() - interval '15 seconds') then
    raise exception 'trop rapide';
  end if;
  insert into parties (joueur_id, liste, points, verbes, duree_s, difficulte, erreurs)
  values (p_joueur, p_liste, p_points, p_verbes, p_duree, p_difficulte, p_erreurs);
  select score_ancien + coalesce((select sum(m) from (
           select max(points) m from parties where joueur_id = p_joueur group by liste) s), 0)
    into v_score from joueurs where id = p_joueur;
  update joueurs set score = v_score,
                     parties_jouees = coalesce(parties_jouees, 0) + 1,
                     captures_total = coalesce(captures_total, 0) + p_verbes
   where id = p_joueur;
  return v_score;
end $$;

-- 6. Classement d'une liste : meilleure partie de chaque élève actif (filtrable par classe).
create or replace function public.classement_liste(p_liste text, p_classe text default null)
returns table (nom_affiche text, classe text, points integer)
language sql stable security definer set search_path = public as $$
  select j.nom_affiche::text, j.classe::text, max(p.points)::integer
    from parties p join joueurs j on j.id = p.joueur_id
   where p.liste = p_liste and j.actif and (p_classe is null or j.classe = p_classe)
   group by j.id, j.nom_affiche, j.classe
   order by 3 desc
   limit 10
$$;

-- 7. Synchronisation d'une classe depuis Evaluator : ajoute les nouveaux, réactive les revenus,
--    masque ceux qui ne sont plus dans la liste. Protégée par le jeton privé.
create or replace function public.synchroniser_classe(p_jeton text, p_classe text, p_noms text[])
returns json language plpgsql security definer set search_path = public as $$
declare v_ajoutes integer; v_reactives integer; v_masques integer;
begin
  if p_jeton is distinct from (select valeur from config_privee where cle = 'jeton_sync') then
    raise exception 'jeton invalide';
  end if;
  if p_noms is null or cardinality(p_noms) = 0 then
    raise exception 'liste vide : rien n''est modifié';  -- ne jamais masquer toute une classe par erreur
  end if;
  with ins as (
    insert into joueurs (classe, nom_affiche)
    select p_classe, n from unnest(p_noms) n
    on conflict (classe, nom_affiche) do nothing
    returning 1)
  select count(*) into v_ajoutes from ins;
  with r as (
    update joueurs set actif = true
     where classe = p_classe and nom_affiche = any (p_noms) and not actif
    returning 1)
  select count(*) into v_reactives from r;
  with m as (
    update joueurs set actif = false
     where classe = p_classe and not (nom_affiche = any (p_noms)) and actif
    returning 1)
  select count(*) into v_masques from m;
  return json_build_object('ajoutes', v_ajoutes, 'reactives', v_reactives, 'masques', v_masques);
end $$;

-- 8. Droits : la clé publique du jeu ne peut plus écrire directement dans "joueurs"
--    (avant, n'importe qui pouvait modifier un score depuis la console du navigateur).
revoke insert, update, delete on public.joueurs from anon, authenticated;
grant select on public.joueurs to anon, authenticated;
grant execute on function public.enregistrer_partie(public.joueurs.id%type, text, integer, integer, integer, text, integer) to anon, authenticated;
grant execute on function public.classement_liste(text, text) to anon, authenticated;
grant execute on function public.synchroniser_classe(text, text, text[]) to anon, authenticated;

-- Vérification : doit afficher les 3 fonctions.
select proname from pg_proc where proname in ('enregistrer_partie', 'classement_liste', 'synchroniser_classe');
