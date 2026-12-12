-- Migration 005 : registre des corrections humaines (directive 4 : boucle de retour « humain dans la boucle »).
--
-- En simple : chaque fois qu'une personne corrige le système, la correction est écrite ici, une ligne par correction.
--   * un étudiant dit « cette recommandation est pertinente / pas pertinente »      -> kind = 'pertinence'
--   * un annotateur ou un administrateur ajoute / retire une compétence d'une offre -> kind = 'skill_offre'
--   * un annotateur ou un administrateur change le métier détecté d'une offre       -> kind = 'metier_offre'
-- Une correction reste « en_attente » jusqu'à ce qu'un administrateur la valide. Seules les corrections « validee »
-- servent au jeu de réentraînement (jobs/export_retraining.py).
--
-- Types des colonnes d'identifiants : copiés de la base réelle (job_offers.id et feedback_events.offer_id = bigint unsigned,
-- candidate_profiles.id, skills_ref.id et users.id = int unsigned), sinon MySQL refuse les clés étrangères.
--
-- À exécuter UNE fois, avec un compte administrateur (pas app_reco) :
--   mysql -u <admin> -p reco_emploi < db/migrations/005_corrections.sql
--   cmd /c "C:\xampp\mysql\bin\mysql.exe" -u root reco_emploi < db/migrations/005_corrections.sql

CREATE TABLE IF NOT EXISTS corrections (
  id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  kind             ENUM('pertinence','skill_offre','metier_offre') NOT NULL,
  offer_id         BIGINT UNSIGNED NOT NULL,
  profile_id       INT UNSIGNED NULL,          -- obligatoire pour 'pertinence', vide sinon
  skill_id         INT UNSIGNED NULL,          -- obligatoire pour 'skill_offre', vide sinon
  action           ENUM('pertinent','non_pertinent','ajouter','retirer','remplacer') NOT NULL,
  old_value        VARCHAR(255) NULL,          -- ancien métier (metier_offre) ; vide sinon
  new_value        VARCHAR(255) NULL,          -- nouveau métier (metier_offre) ; vide sinon
  confidence_shown FLOAT NULL,                 -- score de confiance (0 à 1) affiché à la personne au moment de la correction
  engine_version   VARCHAR(50) NULL,
  corrected_by     INT UNSIGNED NOT NULL,      -- users.id de la personne qui corrige
  status           ENUM('en_attente','validee','rejetee') NOT NULL DEFAULT 'en_attente',
  reviewed_by      INT UNSIGNED NULL,
  reviewed_at      DATETIME NULL,
  comment          VARCHAR(500) NULL,
  created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_corr_status (status, created_at),
  KEY idx_corr_offer (offer_id, kind),
  KEY idx_corr_profile (profile_id),
  CONSTRAINT fk_corr_offer   FOREIGN KEY (offer_id)     REFERENCES job_offers (id)         ON DELETE CASCADE,
  CONSTRAINT fk_corr_profile FOREIGN KEY (profile_id)   REFERENCES candidate_profiles (id) ON DELETE CASCADE,
  CONSTRAINT fk_corr_skill   FOREIGN KEY (skill_id)     REFERENCES skills_ref (id)         ON DELETE CASCADE,
  CONSTRAINT fk_corr_by      FOREIGN KEY (corrected_by) REFERENCES users (id)              ON DELETE CASCADE,
  CONSTRAINT fk_corr_review  FOREIGN KEY (reviewed_by)  REFERENCES users (id)              ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Droits. Le site écrit les corrections et les valide (admin) ; le moteur ne fait que les lire pour l'export.
GRANT SELECT, INSERT ON corrections TO 'app_site'@'localhost';
GRANT UPDATE (status, reviewed_by, reviewed_at, comment) ON corrections TO 'app_site'@'localhost';
GRANT SELECT ON corrections TO 'app_reco'@'localhost';
-- Droits (préfixe reco_emploi. requis pour MariaDB 10.4+)
GRANT SELECT, INSERT ON reco_emploi.corrections TO 'app_site'@'localhost';
GRANT UPDATE (status, reviewed_by, reviewed_at, comment) ON reco_emploi.corrections TO 'app_site'@'localhost';
GRANT SELECT ON reco_emploi.corrections TO 'app_reco'@'localhost';

FLUSH PRIVILEGES;
