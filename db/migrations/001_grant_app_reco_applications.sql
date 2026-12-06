-- Migration 001 — 2026-12-06
-- Donne à app_reco le droit de lire applications
-- (nécessaire pour A10 : ne pas reproposer une offre déjà candidatée)
-- Auteur : B (Douae), demandé par A (Adama)

GRANT SELECT ON reco_emploi.applications TO 'app_reco'@'localhost';
FLUSH PRIVILEGES;
