-- Migration 002 — Photo de profil candidat
-- Auteur : B (site web)
-- À exécuter avec le compte admin MySQL, puis relire par A avant application.

ALTER TABLE candidate_profiles
  ADD COLUMN photo_path VARCHAR(260) NULL
    COMMENT 'Nom du fichier image stocké dans storage/photos/ (jpg ou png)'
    AFTER full_name;
