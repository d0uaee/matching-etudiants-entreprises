-- Migration 006 : score de confiance (0 à 1) de chaque recommandation (directive 4).
--
-- En simple : le moteur calcule une probabilité calibrée que l'offre soit jugée pertinente (src/confidence.py). Elle est écrite
-- dans cette colonne pour que le site l'affiche et la montre à la personne qui valide ou corrige. Tant que la colonne n'existe
-- pas, le moteur continue de fonctionner (il n'écrit simplement pas la confiance).
--
-- À exécuter UNE fois, avec un compte administrateur :
--   mysql -u <admin> -p reco_emploi < db/migrations/006_recommendations_confidence.sql

ALTER TABLE recommendations ADD COLUMN confidence FLOAT NULL AFTER score;
