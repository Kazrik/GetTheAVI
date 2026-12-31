-- Get The A : joueur « Teacher » (31/12/2026) — un seul compte, protégé par un code à 4 chiffres,
-- affiché dans le classement de TOUTES les classes (pour challenger les élèves).
-- AVANT de lancer : remplace __CODE__ ci-dessous par ton code (ex. '4827'), dans Supabase >
-- SQL Editor (ne remets jamais le code dans ce fichier : le dépôt est public).
-- Prérequis : supabase_points_classement.sql déjà exécuté. Peut être relancé (change le code).

-- 1. Le compte (classe « Teacher », jamais touchée par la synchronisation des classes)
insert into public.joueurs (classe, nom_affiche) values ('Teacher', 'Teacher')
on conflict (classe, nom_affiche) do nothing;

-- 2. Le code, illisible avec la clé publique du jeu (même table que le jeton de synchronisation)
insert into public.config_privee values ('code_teacher', '__CODE__')
on conflict (cle) do update set valeur = excluded.valeur;

-- 3. Connexion : renvoie le compte Teacher si le code est bon, sinon rien (après 1 s d'attente,
--    pour décourager les essais en série).
create or replace function public.connexion_teacher(p_code text)
returns json language plpgsql security definer set search_path = public as $$
begin
  -- on ne compare que les chiffres : une espace ou des guillemets copiés avec le code ne gênent plus
  if coalesce(regexp_replace(p_code, '\D', '', 'g'), '') = ''
     or regexp_replace(p_code, '\D', '', 'g') is distinct from
        (select regexp_replace(valeur, '\D', '', 'g') from config_privee where cle = 'code_teacher') then
    perform pg_sleep(1);
    return null;
  end if;
  return (select row_to_json(j) from (
    select id, nom_affiche, classe, score, captures_total, parties_jouees
      from joueurs where classe = 'Teacher' and nom_affiche = 'Teacher') j);
end $$;
grant execute on function public.connexion_teacher(text) to anon, authenticated;

-- 4. Classement d'une liste filtré par classe : Teacher y figure aussi.
create or replace function public.classement_liste(p_liste text, p_classe text default null)
returns table (nom_affiche text, classe text, points integer)
language sql stable security definer set search_path = public as $$
  select j.nom_affiche::text, j.classe::text, max(p.points)::integer
    from parties p join joueurs j on j.id = p.joueur_id
   where p.liste = p_liste and j.actif and (p_classe is null or j.classe = p_classe or j.classe = 'Teacher')
   group by j.id, j.nom_affiche, j.classe
   order by 3 desc
   limit 10
$$;

-- Vérification : doit afficher une ligne « Teacher » et la fonction.
select nom_affiche, classe from public.joueurs where classe = 'Teacher';
select proname from pg_proc where proname = 'connexion_teacher';
