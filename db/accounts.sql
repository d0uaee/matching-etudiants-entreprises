-- =====================================================================
-- Comptes MySQL et droits (moindre privilege)
--   app_site : utilise par le site Flask (personne B)
--   app_reco : utilise par les scripts du moteur (personne A)
--
-- Les mots de passe ci-dessous sont des PLACEHOLDERS. Ne jamais mettre les
-- vrais mots de passe dans GitHub : copier ce fichier en accounts.local.sql
-- (ignore par Git), remplacer les deux CHANGE_ME_..., puis dans le client
-- MySQL (en root) :   SOURCE chemin/vers/db/accounts.local.sql;
--
-- Limite de MySQL : on peut restreindre par table et par colonne, pas par ligne.
-- Les regles "par ligne" (job_offers.source, offer_skills.source) restent donc
-- une regle d'equipe, a verifier en relecture de code.
-- =====================================================================
USE reco_emploi;

CREATE USER IF NOT EXISTS 'app_site'@'localhost' IDENTIFIED BY 'CHANGE_ME_SITE';
CREATE USER IF NOT EXISTS 'app_reco'@'localhost' IDENTIFIED BY 'CHANGE_ME_RECO';

-- =====================================================================
-- app_reco (personne A)
-- Aucun droit sur la table users : A ne voit jamais password_hash (ni les e-mails).
-- =====================================================================

-- A lit seulement
GRANT SELECT ON reco_emploi.companies           TO 'app_reco'@'localhost';
GRANT SELECT ON reco_emploi.profile_occupations TO 'app_reco'@'localhost';
GRANT SELECT ON reco_emploi.profile_skills      TO 'app_reco'@'localhost';
GRANT SELECT ON reco_emploi.profile_languages   TO 'app_reco'@'localhost';
GRANT SELECT ON reco_emploi.profile_experiences TO 'app_reco'@'localhost';
GRANT SELECT ON reco_emploi.feedback_events     TO 'app_reco'@'localhost';

-- A lit, et ecrit seulement quelques colonnes
GRANT SELECT, UPDATE (needs_recompute, computed_version, computed_at)
                                   ON reco_emploi.candidate_profiles TO 'app_reco'@'localhost';
GRANT SELECT, UPDATE (needs_extraction)
                                   ON reco_emploi.cv_files           TO 'app_reco'@'localhost';
GRANT SELECT, UPDATE (last_checked_at)
                                   ON reco_emploi.alerts             TO 'app_reco'@'localhost';

-- A ecrit (tables dont il est le proprietaire)
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.cities                TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.skills_ref            TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.occupations_ref       TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.occupation_skill      TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.skill_relations       TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.offer_embeddings      TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.profile_embeddings    TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.recommendations       TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.skill_gaps            TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.suggested_candidates  TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.cv_suggestions        TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.import_batches        TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.engine_runs           TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.eval_profiles         TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE         ON reco_emploi.annotations           TO 'app_reco'@'localhost';

-- Tables partagees par lignes (regle d'equipe : A ne touche que ses lignes)
--   job_offers  : A ecrit les offres importees (source <> 'plateforme') et les colonnes derivees
--   offer_skills: A ecrit les lignes source = 'extraction'
-- Pas de DELETE sur job_offers : une offre qui disparait passe en status 'expiree'.
GRANT SELECT, INSERT, UPDATE         ON reco_emploi.job_offers   TO 'app_reco'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.offer_skills TO 'app_reco'@'localhost';

-- A cree les notifications, B change leur statut
GRANT SELECT, INSERT ON reco_emploi.notifications TO 'app_reco'@'localhost';

-- =====================================================================
-- app_site (personne B)
-- Aucun droit d'ecriture sur recommendations, skill_gaps, suggested_candidates,
-- referentiels, embeddings, import_batches, engine_runs.
-- =====================================================================

-- B lit seulement
GRANT SELECT ON reco_emploi.cities               TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.skills_ref           TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.occupations_ref      TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.occupation_skill     TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.skill_relations      TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.recommendations      TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.skill_gaps           TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.suggested_candidates TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.import_batches       TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.engine_runs          TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.eval_profiles        TO 'app_site'@'localhost';

-- B ecrit tout (tables dont il est le proprietaire)
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.users               TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.companies           TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.profile_occupations TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.profile_skills      TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.profile_languages   TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.profile_experiences TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.cv_files            TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.applications        TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.invitations         TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.learning_goals      TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.skill_resources     TO 'app_site'@'localhost';
GRANT SELECT, INSERT, UPDATE         ON reco_emploi.annotations         TO 'app_site'@'localhost';

-- Journaux : on ajoute, on ne modifie jamais
GRANT SELECT, INSERT ON reco_emploi.feedback_events TO 'app_site'@'localhost';
GRANT SELECT, INSERT ON reco_emploi.audit_log       TO 'app_site'@'localhost';

-- B modifie la decision seulement (A ecrit la suggestion)
GRANT SELECT, UPDATE (decision) ON reco_emploi.cv_suggestions TO 'app_site'@'localhost';

-- B change le statut des notifications que A a creees
GRANT SELECT, UPDATE (status, attempts, sent_at, read_at)
                                ON reco_emploi.notifications TO 'app_site'@'localhost';

-- Profils : B ecrit tout sauf les colonnes calculees par A
GRANT SELECT, INSERT, DELETE ON reco_emploi.candidate_profiles TO 'app_site'@'localhost';
GRANT UPDATE (user_id, full_name, target_type, contract_prefs, level_num, country, city,
              city_id, radius_km, remote_pref, availability_date, summary, visibility,
              consent_at, profile_version, needs_recompute, updated_at)
      ON reco_emploi.candidate_profiles TO 'app_site'@'localhost';

-- Alertes : B ecrit tout sauf last_checked_at (colonne de A)
GRANT SELECT, INSERT, DELETE ON reco_emploi.alerts TO 'app_site'@'localhost';
GRANT UPDATE (profile_id, name, keywords, contract, country, city, level_num, frequency, active)
      ON reco_emploi.alerts TO 'app_site'@'localhost';

-- Offres : B ecrit les champs saisis par l'entreprise, pas les colonnes derivees
-- (lang, level_num, city_id, occupation_id, occupation_conf, dedupe_hash sont a A)
GRANT SELECT, DELETE ON reco_emploi.job_offers TO 'app_site'@'localhost';
GRANT INSERT (source, external_id, company_id, company_name, title, description, contract,
              country, city, remote, listed_at, deadline, source_url, status, needs_extraction)
      ON reco_emploi.job_offers TO 'app_site'@'localhost';
GRANT UPDATE (company_id, company_name, title, description, contract, country, city, remote,
              listed_at, deadline, source_url, status, needs_extraction)
      ON reco_emploi.job_offers TO 'app_site'@'localhost';

-- B ecrit les lignes source = 'entreprise' (regle d'equipe)
GRANT SELECT, INSERT, UPDATE, DELETE ON reco_emploi.offer_skills TO 'app_site'@'localhost';

FLUSH PRIVILEGES;
