-- Migration 003 — Droit d'écriture sur job_offers.level_num pour app_site
-- Auteur : B (site web), demande d'Adama (A)
-- Contexte : app_site doit pouvoir écrire la colonne level_num lors de
--            l'insertion ou de la mise à jour d'une offre via le site.
--            Sans ce GRANT, tout nouvel environnement échoue au premier
--            INSERT ou UPDATE qui touche cette colonne.

GRANT INSERT (level_num), UPDATE (level_num)
  ON reco_emploi.job_offers
  TO 'app_site'@'localhost';

FLUSH PRIVILEGES;
