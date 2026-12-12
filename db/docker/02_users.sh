#!/bin/bash
# Crée les utilisateurs MySQL et applique les droits.
# Appelé par le conteneur MariaDB au premier démarrage
# (fichier monté dans /docker-entrypoint-initdb.d/).
#
# Variables attendues (définies dans docker-compose.yml via .env) :
#   MYSQL_ROOT_PASSWORD, APP_SITE_PASSWORD, APP_RECO_PASSWORD
set -e

# Remplace 'localhost' par '%' (réseau Docker inter-conteneurs) et les
# mots de passe placeholder par ceux fournis dans l'environnement.
sed \
  -e "s/@'localhost'/@'%'/g" \
  -e "s/CHANGE_ME_SITE/${APP_SITE_PASSWORD}/g" \
  -e "s/CHANGE_ME_RECO/${APP_RECO_PASSWORD}/g" \
  /db-init/accounts.sql \
  | mysql -u root -p"${MYSQL_ROOT_PASSWORD}"
