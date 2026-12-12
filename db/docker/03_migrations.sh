#!/bin/bash
# Applique toutes les migrations dans l'ordre alphanumérique.
# Les GRANT éventuels utilisent '@localhost' en développement local ;
# on les remplace par '@%' pour les connexions Docker inter-conteneurs.
set -e

for f in $(ls /db-init/migrations/*.sql 2>/dev/null | sort); do
    echo "[migration] $f"
    sed "s/@'localhost'/@'%'/g" "$f" \
        | mysql -u root -p"${MYSQL_ROOT_PASSWORD}" reco_emploi
done
echo "[migration] toutes les migrations appliquées."
