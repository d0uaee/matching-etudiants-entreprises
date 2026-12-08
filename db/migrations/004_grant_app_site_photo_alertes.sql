-- Migration 004 — Droits manquants pour app_site (photo de profil, envoi des alertes)
-- Auteur : B (site web). À relire par A (Adama).
-- À exécuter avec le compte admin MySQL, APRÈS la migration 003.
--
-- Contexte : en passant le site sur le compte app_site (au lieu de root),
-- trois écritures du site étaient refusées par MySQL.
--
-- 1. Photo de profil : la colonne photo_path a été ajoutée par la migration 002,
--    mais app_site n'avait pas le droit de la modifier.
GRANT UPDATE (photo_path) ON reco_emploi.candidate_profiles TO 'app_site'@'localhost';

-- 2. et 3. Envoi des alertes (commande « flask send-alerts », étape B9).
--    Le schéma prévoyait que A crée les notifications et écrive
--    alerts.last_checked_at. En pratique, c'est le site qui envoie les alertes
--    (A n'a pas de tâche d'alertes). Ces deux écritures passent donc à B.
--    Un seul auteur par colonne reste vrai : app_reco ne les écrit pas.
GRANT INSERT ON reco_emploi.notifications TO 'app_site'@'localhost';
GRANT UPDATE (last_checked_at) ON reco_emploi.alerts TO 'app_site'@'localhost';

FLUSH PRIVILEGES;
