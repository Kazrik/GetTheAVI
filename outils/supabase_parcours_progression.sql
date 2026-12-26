-- Get The A : parcours (Vocabulary, Grammar, VI) + progression sauvegardée (2026-12-26)
-- À coller dans Supabase > SQL Editor > New query, puis Run. Peut être relancé sans risque.
-- Prérequis : supabase_points_classement.sql déjà exécuté (tables joueurs, parties, config_privee).

-- 1. Parcours créés par Evaluator : le lien du jeu ne porte qu'un code court (?p=code), le contenu
--    (verbes, vocabulaire, grammaire, mode détail / mélangé) est lu ici. Écriture réservée à
--    Evaluator (jeton privé), lecture libre par code.
create table if not exists public.parcours (
  code text primary key,
  contenu jsonb not null,
  classe text,
  cree_le timestamptz not null default now(),
  maj timestamptz not null default now()
);
alter table public.parcours enable row level security;   -- aucune policy : accès via les fonctions

create or replace function public.enregistrer_parcours(p_jeton text, p_code text, p_contenu jsonb, p_classe text default null)
returns void language plpgsql security definer set search_path = public as $$
begin
  if p_jeton is distinct from (select valeur from config_privee where cle = 'jeton_sync') then
    raise exception 'jeton invalide';
  end if;
  if p_code !~ '^[a-z0-9-]{3,60}$' or length(p_contenu::text) > 600000 then
    raise exception 'parcours invalide';
  end if;
  insert into parcours (code, contenu, classe) values (p_code, p_contenu, p_classe)
  on conflict (code) do update set contenu = excluded.contenu, classe = excluded.classe, maj = now();
end $$;

create or replace function public.lire_parcours(p_code text)
returns jsonb language sql stable security definer set search_path = public as $$
  select contenu from parcours where code = p_code
$$;

-- 2. Progression d'un élève dans un parcours : éléments acquis + partie en cours (enregistrée à
--    la sortie de chaque lieu terminé). Un seul enregistrement par élève et par parcours.
do $$
declare t text;
begin
  select format_type(atttypid, atttypmod) into t from pg_attribute
   where attrelid = 'public.joueurs'::regclass and attname = 'id';
  execute format($f$
    create table if not exists public.progressions (
      joueur_id %s not null references public.joueurs(id) on delete cascade,
      parcours text not null,
      etat jsonb not null,
      maj timestamptz not null default now(),
      primary key (joueur_id, parcours)
    )$f$, t);
end $$;
alter table public.progressions enable row level security;

create or replace function public.sauver_progression(p_joueur public.joueurs.id%type, p_parcours text, p_etat jsonb)
returns void language plpgsql security definer set search_path = public as $$
begin
  if length(coalesce(p_parcours, '')) = 0 or length(p_parcours) > 200 or length(p_etat::text) > 80000 then
    raise exception 'valeurs hors limites';
  end if;
  if not exists (select 1 from joueurs where id = p_joueur and actif) then
    raise exception 'joueur inconnu';
  end if;
  insert into progressions (joueur_id, parcours, etat) values (p_joueur, p_parcours, p_etat)
  on conflict (joueur_id, parcours) do update set etat = excluded.etat, maj = now();
end $$;

create or replace function public.lire_progression(p_joueur public.joueurs.id%type, p_parcours text)
returns jsonb language sql stable security definer set search_path = public as $$
  select etat from progressions where joueur_id = p_joueur and parcours = p_parcours
$$;

-- Vue professeur (Evaluator) : avancement de chaque élève d'une classe sur un parcours.
create or replace function public.progressions_parcours(p_jeton text, p_parcours text)
returns table (nom_affiche text, classe text, etat jsonb, maj timestamptz)
language plpgsql stable security definer set search_path = public as $$
begin
  if p_jeton is distinct from (select valeur from config_privee where cle = 'jeton_sync') then
    raise exception 'jeton invalide';
  end if;
  return query select j.nom_affiche::text, j.classe::text, p.etat, p.maj
    from progressions p join joueurs j on j.id = p.joueur_id
   where p.parcours = p_parcours and j.actif order by j.classe, j.nom_affiche;
end $$;

-- 3. Parties plus longues qu'une liste de verbes (une séquence de vocabulaire peut compter
--    80 mots) : limites relevées dans enregistrer_partie (même calcul qu'avant).
create or replace function public.enregistrer_partie(
  p_joueur public.joueurs.id%type, p_liste text, p_points integer, p_verbes integer,
  p_duree integer, p_difficulte text, p_erreurs integer)
returns integer language plpgsql security definer set search_path = public as $$
declare v_score integer;
begin
  if p_points < 0 or p_points > 20000 or p_verbes < 0 or p_verbes > 400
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

-- 4. Droits.
grant execute on function public.enregistrer_parcours(text, text, jsonb, text) to anon, authenticated;
grant execute on function public.lire_parcours(text) to anon, authenticated;
grant execute on function public.sauver_progression(public.joueurs.id%type, text, jsonb) to anon, authenticated;
grant execute on function public.lire_progression(public.joueurs.id%type, text) to anon, authenticated;
grant execute on function public.progressions_parcours(text, text) to anon, authenticated;

-- Vérification : doit afficher les 5 nouvelles fonctions.
select proname from pg_proc where proname in
  ('enregistrer_parcours', 'lire_parcours', 'sauver_progression', 'lire_progression', 'progressions_parcours');
