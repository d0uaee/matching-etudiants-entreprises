#!/bin/sh
# Initialisation de la base MySQL DU CONTENEUR (exécuté une seule fois, au premier démarrage, quand le volume est vide).
#
# En simple : reproduit ce que tu as fait à la main sur ton PC, dans l'ordre :
#   1. crée les tables (db/schema.sql) ;
#   2. crée les comptes app_reco et app_site avec leurs droits (db/accounts.sql) ;
#   3. donne à ces comptes les mots de passe choisis dans docker.env ;
#   4. applique les migrations (db/migrations/*.sql) dans l'ordre.
# Différence avec ton PC : dans Docker le moteur et la base sont deux machines différentes, donc les comptes doivent être
# autorisés depuis n'importe quelle adresse du réseau Docker ('%') et non seulement 'localhost' ; le script remplace donc
# 'localhost' par '%' au passage (seulement dans ce conteneur : les fichiers .sql ne sont pas modifiés).
# Les mots de passe ne doivent contenir que des lettres et des chiffres.
set -e
DB="$MYSQL_DATABASE"
run() { mysql -uroot -p"$MYSQL_ROOT_PASSWORD" "$@"; }
anywhere() { sed "s/'localhost'/'%'/g" "$1"; }

echo "[init] tables"
run "$DB" < /db/schema.sql
echo "[init] comptes et droits"
anywhere /db/accounts.sql | run "$DB"
run -e "ALTER USER 'app_reco'@'%' IDENTIFIED BY '$DB_RECO_PASSWORD'; ALTER USER 'app_site'@'%' IDENTIFIED BY '$DB_SITE_PASSWORD'; FLUSH PRIVILEGES;"
for f in /db/migrations/*.sql; do
  echo "[init] migration $(basename "$f")"
  # --force : une migration déjà incluse dans schema.sql (colonne existante) affiche une erreur mais n'arrête pas l'initialisation
  anywhere "$f" | run --force "$DB" || true
done
echo "[init] terminé"
