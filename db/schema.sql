-- =====================================================================
-- Schema MySQL / MariaDB - plateforme de matching stage et emploi
-- Version 1 (18 novembre 2026)
--
-- Regle : une colonne, un seul auteur en ecriture (voir db/README.md).
--   [A] = ecrit par la personne A (scripts Python du moteur)
--   [B] = ecrit par la personne B (site Flask)
-- Tout changement de schema passe par un fichier db/migrations/NNN_titre.sql
-- =====================================================================

CREATE DATABASE IF NOT EXISTS reco_emploi
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE reco_emploi;

SET FOREIGN_KEY_CHECKS = 0;

-- ---------------------------------------------------------------------
-- 1. Comptes et entreprises                                      [B]
-- ---------------------------------------------------------------------
CREATE TABLE users (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT,
  email          VARCHAR(255) NOT NULL,
  password_hash  VARCHAR(255) NOT NULL,
  role           ENUM('candidat','entreprise','admin') NOT NULL,
  email_verified TINYINT(1) NOT NULL DEFAULT 0,
  is_active      TINYINT(1) NOT NULL DEFAULT 1,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login_at  DATETIME NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE companies (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id     INT UNSIGNED NOT NULL,
  name        VARCHAR(255) NOT NULL,
  sector      VARCHAR(120) NULL,
  size_range  VARCHAR(30)  NULL,
  city        VARCHAR(120) NULL,
  country     VARCHAR(100) NULL,
  website     VARCHAR(255) NULL,
  description TEXT NULL,
  logo_name   VARCHAR(100) NULL,
  verified    TINYINT(1) NOT NULL DEFAULT 0,      -- ecrit par l'admin via le site
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_companies_user (user_id),
  CONSTRAINT fk_companies_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 2. Referentiels (ESCO, villes)                                 [A]
-- ---------------------------------------------------------------------
CREATE TABLE cities (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name         VARCHAR(150) NOT NULL,
  country_code CHAR(2) NOT NULL,
  country      VARCHAR(100) NULL,
  latitude     DECIMAL(9,6) NULL,
  longitude    DECIMAL(9,6) NULL,
  population   INT UNSIGNED NULL,
  geonames_id  INT UNSIGNED NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_cities_geonames (geonames_id),
  KEY idx_cities_name (name, country_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE skills_ref (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  uri        VARCHAR(255) NULL,                 -- URI ESCO ; NULL pour la liste maison
  label_fr   VARCHAR(255) NULL,
  label_en   VARCHAR(255) NULL,
  alt_labels JSON NULL,                         -- synonymes
  skill_type VARCHAR(30) NULL,
  origin     ENUM('esco','maison') NOT NULL DEFAULT 'esco',
  idf        FLOAT NULL,                        -- poids w(s) du plan, recalcule chaque semaine
  PRIMARY KEY (id),
  UNIQUE KEY uq_skills_uri (uri),
  KEY idx_skills_fr (label_fr(100)),
  KEY idx_skills_en (label_en(100))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE occupations_ref (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  uri        VARCHAR(255) NOT NULL,
  label_fr   VARCHAR(255) NULL,
  label_en   VARCHAR(255) NULL,
  alt_labels JSON NULL,
  isco_code  VARCHAR(10) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_occupations_uri (uri),
  KEY idx_occ_isco (isco_code),
  KEY idx_occ_fr (label_fr(100)),
  KEY idx_occ_en (label_en(100))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE occupation_skill (
  occupation_id INT UNSIGNED NOT NULL,
  skill_id      INT UNSIGNED NOT NULL,
  relation      ENUM('essential','optional') NOT NULL,
  PRIMARY KEY (occupation_id, skill_id),
  CONSTRAINT fk_osk_occ   FOREIGN KEY (occupation_id) REFERENCES occupations_ref(id) ON DELETE CASCADE,
  CONSTRAINT fk_osk_skill FOREIGN KEY (skill_id)      REFERENCES skills_ref(id)      ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE skill_relations (
  skill_id         INT UNSIGNED NOT NULL,
  related_skill_id INT UNSIGNED NOT NULL,
  relation         VARCHAR(30) NOT NULL,
  PRIMARY KEY (skill_id, related_skill_id, relation),
  CONSTRAINT fk_srel_a FOREIGN KEY (skill_id)         REFERENCES skills_ref(id) ON DELETE CASCADE,
  CONSTRAINT fk_srel_b FOREIGN KEY (related_skill_id) REFERENCES skills_ref(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 3. Profils candidats                                  [B] sauf indication
-- ---------------------------------------------------------------------
CREATE TABLE candidate_profiles (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id          INT UNSIGNED NULL,              -- NULL pour les profils de test (A8)
  full_name        VARCHAR(150) NULL,
  target_type      ENUM('stage','alternance','emploi') NOT NULL DEFAULT 'stage',
  contract_prefs   SET('stage','alternance','CDD','CDI','freelance') NULL,
  level_num        TINYINT UNSIGNED NULL,          -- 0 etudiant .. 4 expert
  country          VARCHAR(100) NULL,
  city             VARCHAR(120) NULL,
  city_id          INT UNSIGNED NULL,
  radius_km        SMALLINT UNSIGNED NULL,
  remote_pref      ENUM('non','hybride','oui','indifferent') NOT NULL DEFAULT 'indifferent',
  availability_date DATE NULL,
  summary          TEXT NULL,
  visibility       ENUM('prive','visible') NOT NULL DEFAULT 'prive',
  consent_at       DATETIME NULL,
  profile_version  INT UNSIGNED NOT NULL DEFAULT 1,   -- B l'incremente a chaque enregistrement
  needs_recompute  TINYINT(1) NOT NULL DEFAULT 1,     -- B met 1, A remet 0   (A)
  computed_version INT UNSIGNED NOT NULL DEFAULT 0,   --                      (A)
  computed_at      DATETIME NULL,                     --                      (A)
  created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,   -- B le met a jour lui-meme (pas de ON UPDATE : A modifie la ligne aussi)
  PRIMARY KEY (id),
  UNIQUE KEY uq_profiles_user (user_id),
  KEY idx_profiles_recompute (needs_recompute),
  KEY idx_profiles_visibility (visibility),
  CONSTRAINT fk_profiles_user FOREIGN KEY (user_id) REFERENCES users(id)  ON DELETE CASCADE,
  CONSTRAINT fk_profiles_city FOREIGN KEY (city_id) REFERENCES cities(id) ON DELETE SET NULL,
  CONSTRAINT ck_profiles_level CHECK (level_num IS NULL OR level_num BETWEEN 0 AND 4)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE profile_occupations (            -- metiers vises (1 a 3)
  profile_id    INT UNSIGNED NOT NULL,
  occupation_id INT UNSIGNED NOT NULL,
  rank_pos      TINYINT UNSIGNED NOT NULL DEFAULT 1,
  PRIMARY KEY (profile_id, occupation_id),
  UNIQUE KEY uq_profocc_rank (profile_id, rank_pos),
  CONSTRAINT fk_profocc_profile FOREIGN KEY (profile_id)    REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_profocc_occ     FOREIGN KEY (occupation_id) REFERENCES occupations_ref(id)    ON DELETE CASCADE,
  CONSTRAINT ck_profocc_rank CHECK (rank_pos BETWEEN 1 AND 3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE profile_skills (
  profile_id INT UNSIGNED NOT NULL,
  skill_id   INT UNSIGNED NOT NULL,
  level      TINYINT UNSIGNED NOT NULL DEFAULT 3,     -- 1 a 5
  origin     ENUM('utilisateur','cv') NOT NULL DEFAULT 'utilisateur',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (profile_id, skill_id),
  KEY idx_pskills_skill (skill_id),
  CONSTRAINT fk_pskills_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_pskills_skill   FOREIGN KEY (skill_id)   REFERENCES skills_ref(id)         ON DELETE CASCADE,
  CONSTRAINT ck_pskills_level CHECK (level BETWEEN 1 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE profile_languages (
  profile_id  INT UNSIGNED NOT NULL,
  lang_code   CHAR(2) NOT NULL,                       -- fr, en, ar ...
  level_cecrl TINYINT UNSIGNED NOT NULL,              -- 1 (A1) a 6 (C2)
  PRIMARY KEY (profile_id, lang_code),
  CONSTRAINT fk_plang_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT ck_plang_level CHECK (level_cecrl BETWEEN 1 AND 6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE profile_experiences (            -- experiences, projets, formations
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  profile_id   INT UNSIGNED NOT NULL,
  kind         ENUM('experience','projet','formation') NOT NULL DEFAULT 'experience',
  title        VARCHAR(255) NOT NULL,
  organization VARCHAR(255) NULL,
  start_date   DATE NULL,
  end_date     DATE NULL,
  description  TEXT NULL,
  PRIMARY KEY (id),
  KEY idx_pexp_profile (profile_id),
  CONSTRAINT fk_pexp_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 4. Offres                                                   [A ou B]
--    source <> 'plateforme' : offres importees, tout est ecrit par A
--    source  = 'plateforme' : offres des entreprises, B ecrit les champs
--    saisis, le statut et needs_extraction ; A ecrit seulement
--    occupation_id, occupation_conf, level_num, lang, dedupe_hash, city_id
-- ---------------------------------------------------------------------
CREATE TABLE job_offers (
  id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  source           VARCHAR(50)  NOT NULL,
  external_id      VARCHAR(120) NULL,                 -- NULL autorise pour les offres de la plateforme
  company_id       INT UNSIGNED NULL,
  company_name     VARCHAR(255) NULL,                 -- nom brut pour les offres importees
  title            VARCHAR(255) NOT NULL,
  description      MEDIUMTEXT NOT NULL,
  lang             CHAR(2) NULL,
  contract         ENUM('stage','alternance','CDD','CDI','freelance') NULL,
  level_num        TINYINT UNSIGNED NULL,
  country          VARCHAR(100) NULL,
  city             VARCHAR(120) NULL,
  city_id          INT UNSIGNED NULL,
  remote           ENUM('non','hybride','oui') NOT NULL DEFAULT 'non',
  listed_at        DATETIME NULL,
  deadline         DATE NULL,
  source_url       VARCHAR(1000) NULL,
  status           ENUM('brouillon','en_attente','publiee','expiree','fermee','doublon')
                   NOT NULL DEFAULT 'brouillon',
  occupation_id    INT UNSIGNED NULL,
  occupation_conf  FLOAT NULL,
  dedupe_hash      CHAR(40) NULL,
  needs_extraction TINYINT(1) NOT NULL DEFAULT 1,
  created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_offers_source_ext (source, external_id),
  KEY idx_offers_status (status, listed_at),
  KEY idx_offers_hash (dedupe_hash),
  KEY idx_offers_occ (occupation_id),
  KEY idx_offers_company (company_id),
  KEY idx_offers_extraction (needs_extraction),
  FULLTEXT KEY ft_offers (title, description),
  CONSTRAINT fk_offers_company FOREIGN KEY (company_id)    REFERENCES companies(id)       ON DELETE CASCADE,
  CONSTRAINT fk_offers_city    FOREIGN KEY (city_id)       REFERENCES cities(id)          ON DELETE SET NULL,
  CONSTRAINT fk_offers_occ     FOREIGN KEY (occupation_id) REFERENCES occupations_ref(id) ON DELETE SET NULL,
  CONSTRAINT ck_offers_level CHECK (level_num IS NULL OR level_num BETWEEN 0 AND 4)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE offer_skills (
  offer_id   BIGINT UNSIGNED NOT NULL,
  skill_id   INT UNSIGNED NOT NULL,
  importance ENUM('requise','souhaitee') NOT NULL DEFAULT 'requise',
  source     ENUM('extraction','entreprise') NOT NULL,   -- extraction = A, entreprise = B
  confidence FLOAT NOT NULL DEFAULT 1,
  PRIMARY KEY (offer_id, skill_id, source),
  KEY idx_oskills_skill (skill_id),
  CONSTRAINT fk_oskills_offer FOREIGN KEY (offer_id) REFERENCES job_offers(id) ON DELETE CASCADE,
  CONSTRAINT fk_oskills_skill FOREIGN KEY (skill_id) REFERENCES skills_ref(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 5. CV deposes et suggestions
-- ---------------------------------------------------------------------
CREATE TABLE cv_files (                                        -- [B], sauf needs_extraction (A)
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  profile_id       INT UNSIGNED NOT NULL,
  stored_name      VARCHAR(64) NOT NULL,
  original_name    VARCHAR(255) NULL,
  size_bytes       INT UNSIGNED NULL,
  uploaded_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  needs_extraction TINYINT(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  UNIQUE KEY uq_cv_stored (stored_name),
  KEY idx_cv_profile (profile_id),
  KEY idx_cv_extraction (needs_extraction),
  CONSTRAINT fk_cv_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE cv_suggestions (                                  -- [A], sauf decision (B)
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  cv_file_id INT UNSIGNED NOT NULL,
  profile_id INT UNSIGNED NOT NULL,
  skill_id   INT UNSIGNED NOT NULL,
  confidence FLOAT NOT NULL DEFAULT 1,
  decision   ENUM('en_attente','acceptee','refusee') NOT NULL DEFAULT 'en_attente',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_cvsug (cv_file_id, skill_id),
  KEY idx_cvsug_profile (profile_id, decision),
  CONSTRAINT fk_cvsug_file    FOREIGN KEY (cv_file_id) REFERENCES cv_files(id)           ON DELETE CASCADE,
  CONSTRAINT fk_cvsug_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_cvsug_skill   FOREIGN KEY (skill_id)   REFERENCES skills_ref(id)         ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 6. Resultats du moteur                                         [A]
--    (le mot "rank" est reserve en MySQL 8 : la colonne s'appelle rank_pos)
-- ---------------------------------------------------------------------
CREATE TABLE offer_embeddings (
  offer_id   BIGINT UNSIGNED NOT NULL,
  model      VARCHAR(100) NOT NULL,
  dim        SMALLINT UNSIGNED NOT NULL,
  embedding  BLOB NOT NULL,                                 -- float32 en octets
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (offer_id),
  CONSTRAINT fk_oemb_offer FOREIGN KEY (offer_id) REFERENCES job_offers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE profile_embeddings (
  profile_id INT UNSIGNED NOT NULL,
  model      VARCHAR(100) NOT NULL,
  dim        SMALLINT UNSIGNED NOT NULL,
  embedding  BLOB NOT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (profile_id),
  CONSTRAINT fk_pemb_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE recommendations (
  profile_id     INT UNSIGNED NOT NULL,
  offer_id       BIGINT UNSIGNED NOT NULL,
  rank_pos       TINYINT UNSIGNED NOT NULL,
  score          FLOAT NOT NULL,
  explanation    JSON NULL,
  engine_version VARCHAR(50) NOT NULL,
  computed_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (profile_id, offer_id),
  KEY idx_reco_rank (profile_id, rank_pos),
  CONSTRAINT fk_reco_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_reco_offer   FOREIGN KEY (offer_id)   REFERENCES job_offers(id)         ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE skill_gaps (
  profile_id      INT UNSIGNED NOT NULL,
  skill_id        INT UNSIGNED NOT NULL,
  priority        FLOAT NOT NULL,
  offers_unlocked INT UNSIGNED NOT NULL DEFAULT 0,
  computed_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (profile_id, skill_id),
  CONSTRAINT fk_gaps_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_gaps_skill   FOREIGN KEY (skill_id)   REFERENCES skills_ref(id)         ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE suggested_candidates (
  offer_id       BIGINT UNSIGNED NOT NULL,
  profile_id     INT UNSIGNED NOT NULL,
  score          FLOAT NOT NULL,
  explanation    JSON NULL,
  engine_version VARCHAR(50) NOT NULL,
  computed_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (offer_id, profile_id),
  CONSTRAINT fk_sugc_offer   FOREIGN KEY (offer_id)   REFERENCES job_offers(id)         ON DELETE CASCADE,
  CONSTRAINT fk_sugc_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 7. Retours, alertes, notifications
-- ---------------------------------------------------------------------
CREATE TABLE feedback_events (                                 -- [B]
  id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  profile_id     INT UNSIGNED NOT NULL,
  offer_id       BIGINT UNSIGNED NOT NULL,
  event_type     ENUM('impression','vue','clic_externe','favori','retrait_favori','rejet','candidature') NOT NULL,
  reason         VARCHAR(50) NULL,                             -- motif du rejet
  position_shown TINYINT UNSIGNED NULL,                        -- position affichee dans la liste
  engine_version VARCHAR(50) NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_fb_profile (profile_id, created_at),
  KEY idx_fb_offer (offer_id, event_type),
  KEY idx_fb_type (event_type, created_at),
  CONSTRAINT fk_fb_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_fb_offer   FOREIGN KEY (offer_id)   REFERENCES job_offers(id)         ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE alerts (                                          -- [B], sauf last_checked_at (A)
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  profile_id      INT UNSIGNED NOT NULL,
  name            VARCHAR(100) NOT NULL,
  keywords        VARCHAR(255) NULL,
  contract        ENUM('stage','alternance','CDD','CDI','freelance') NULL,
  country         VARCHAR(100) NULL,
  city            VARCHAR(120) NULL,
  level_num       TINYINT UNSIGNED NULL,
  frequency       ENUM('immediate','quotidienne') NOT NULL DEFAULT 'quotidienne',
  active          TINYINT(1) NOT NULL DEFAULT 1,
  last_checked_at DATETIME NULL,
  created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_alerts_active (active),
  CONSTRAINT fk_alerts_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE notifications (                                   -- [A] cree, [B] met a jour
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  alert_id   INT UNSIGNED NOT NULL,
  offer_id   BIGINT UNSIGNED NOT NULL,
  status     ENUM('pending','sent','error') NOT NULL DEFAULT 'pending',
  attempts   TINYINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  sent_at    DATETIME NULL,
  read_at    DATETIME NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_notif (alert_id, offer_id),
  KEY idx_notif_status (status),
  CONSTRAINT fk_notif_alert FOREIGN KEY (alert_id) REFERENCES alerts(id)     ON DELETE CASCADE,
  CONSTRAINT fk_notif_offer FOREIGN KEY (offer_id) REFERENCES job_offers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 8. Candidatures et invitations                                 [B]
-- ---------------------------------------------------------------------
CREATE TABLE applications (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  profile_id INT UNSIGNED NOT NULL,
  offer_id   BIGINT UNSIGNED NOT NULL,
  message    TEXT NULL,
  status     ENUM('envoyee','vue','entretien','refusee','acceptee') NOT NULL DEFAULT 'envoyee',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_app (profile_id, offer_id),
  CONSTRAINT fk_app_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_app_offer   FOREIGN KEY (offer_id)   REFERENCES job_offers(id)         ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE invitations (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  offer_id     BIGINT UNSIGNED NOT NULL,
  profile_id   INT UNSIGNED NOT NULL,
  message      VARCHAR(500) NULL,
  status       ENUM('envoyee','acceptee','refusee') NOT NULL DEFAULT 'envoyee',
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  responded_at DATETIME NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_inv (offer_id, profile_id),
  CONSTRAINT fk_inv_offer   FOREIGN KEY (offer_id)   REFERENCES job_offers(id)         ON DELETE CASCADE,
  CONSTRAINT fk_inv_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 9. Suivi des imports et des versions du moteur                 [A]
-- ---------------------------------------------------------------------
CREATE TABLE import_batches (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  source           VARCHAR(50) NOT NULL,
  file_name        VARCHAR(255) NULL,
  status           ENUM('running','done','failed') NOT NULL DEFAULT 'running',
  started_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  finished_at      DATETIME NULL,
  rows_read        INT UNSIGNED NOT NULL DEFAULT 0,
  rows_inserted    INT UNSIGNED NOT NULL DEFAULT 0,
  rows_updated     INT UNSIGNED NOT NULL DEFAULT 0,
  rows_rejected    INT UNSIGNED NOT NULL DEFAULT 0,
  rejected_reasons JSON NULL,
  error_message    TEXT NULL,
  PRIMARY KEY (id),
  KEY idx_batches_started (started_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE engine_runs (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT,
  engine_version VARCHAR(50) NOT NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  metrics        JSON NULL,
  notes          TEXT NULL,
  PRIMARY KEY (id),
  KEY idx_runs_version (engine_version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 10. Jeu de test annote (A8)                                    [A]
-- ---------------------------------------------------------------------
CREATE TABLE eval_profiles (
  profile_id INT UNSIGNED NOT NULL,
  segment    VARCHAR(30) NOT NULL,                            -- informatique, donnees, gestion ...
  split      ENUM('dev','test') NOT NULL,
  origin     ENUM('volontaire','synthetique') NOT NULL,
  PRIMARY KEY (profile_id),
  CONSTRAINT fk_evalp_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE annotations (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  profile_id INT UNSIGNED NOT NULL,
  offer_id   BIGINT UNSIGNED NOT NULL,
  annotator  VARCHAR(30) NOT NULL,                            -- une ligne par juge
  label      TINYINT UNSIGNED NOT NULL,                       -- 0, 1 ou 2
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_annot (profile_id, offer_id, annotator),
  CONSTRAINT fk_annot_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_annot_offer   FOREIGN KEY (offer_id)   REFERENCES job_offers(id)         ON DELETE CASCADE,
  CONSTRAINT ck_annot_label CHECK (label BETWEEN 0 AND 2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 11. Tables propres au site                                     [B]
-- ---------------------------------------------------------------------
CREATE TABLE learning_goals (
  profile_id INT UNSIGNED NOT NULL,
  skill_id   INT UNSIGNED NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (profile_id, skill_id),
  CONSTRAINT fk_goals_profile FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  CONSTRAINT fk_goals_skill   FOREIGN KEY (skill_id)   REFERENCES skills_ref(id)         ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE skill_resources (
  id       INT UNSIGNED NOT NULL AUTO_INCREMENT,
  skill_id INT UNSIGNED NOT NULL,
  title    VARCHAR(255) NOT NULL,
  url      VARCHAR(500) NOT NULL,
  PRIMARY KEY (id),
  KEY idx_res_skill (skill_id),
  CONSTRAINT fk_res_skill FOREIGN KEY (skill_id) REFERENCES skills_ref(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE audit_log (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  admin_user_id INT UNSIGNED NULL,
  action        VARCHAR(50) NOT NULL,
  target_type   VARCHAR(30) NULL,
  target_id     VARCHAR(50) NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_audit_created (created_at),
  CONSTRAINT fk_audit_user FOREIGN KEY (admin_user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
