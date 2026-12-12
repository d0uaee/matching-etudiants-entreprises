"""Outil ponctuel de réparation : vérifier et reconstruire les données des offres après une suppression accidentelle.

En simple
---------
Après un `DELETE` malheureux dans job_offers, la suppression en cascade a aussi vidé offer_skills, offer_embeddings, recommendations
et feedback_events. Une fois job_offers et offer_skills remis en place (dump de Douae), ce script :

  check       compare les identifiants de la table job_offers avec ceux du fichier models/offer_ids.npy (les offres qui avaient un
              embedding) et dit s'ils correspondent : c'est la preuve que les offres restaurées sont les mêmes qu'avant ;
  embeddings  recopie les vecteurs de models/offer_emb.npy dans la table offer_embeddings (quelques secondes, au lieu d'encoder
              de nouveau 50 000 offres pendant des heures).

Depuis recsys/, environnement virtuel activé, fichier .env présent :
    python -m jobs.restore_offer_data check
    python -m jobs.restore_offer_data embeddings
"""
import argparse

import numpy as np


def compare_ids(db_ids, cache_ids):
    """(dans le cache mais pas en base, en base mais pas dans le cache)."""
    db, cache = {int(i) for i in db_ids}, {int(i) for i in cache_ids}
    return sorted(cache - db), sorted(db - cache)


def cmd_check(args):
    """Compare les offres de la base et celles du cache d'embeddings, et dit si les numéros d'offres sont restés les mêmes."""
    from sqlalchemy import text
    from src import embeddings as em
    from src.db import get_engine
    engine = get_engine()
    with engine.connect() as conn:
        db_ids = [r[0] for r in conn.execute(text("SELECT id FROM job_offers WHERE status <> 'doublon'"))]
        skills = conn.execute(text("SELECT COUNT(*) FROM offer_skills")).scalar()
    cache_ids, _ = em.load_cache()
    missing, extra = compare_ids(db_ids, cache_ids)
    print(f"offres en base : {len(db_ids)} | offres dans le cache d'embeddings : {len(cache_ids)} | lignes offer_skills : {skills}")
    print(f"dans le cache mais ABSENTES de la base : {len(missing)}  {missing[:10]}")
    print(f"en base mais absentes du cache (offres plus récentes) : {len(extra)}  {extra[:10]}")
    if not missing and len(db_ids) > 0:
        print("OK : toutes les offres du cache sont de retour avec le même identifiant.")
    else:
        print("ATTENTION : des offres manquent ou n'ont pas le même numéro qu'avant. Ne pas relancer les tâches planifiées.")


def cmd_embeddings(args):
    """Recopie dans la table offer_embeddings les vecteurs du cache pour les offres qui existent en base (par paquets de 1 000)."""
    from sqlalchemy import text
    from src import embeddings as em
    from src.db import get_engine
    engine = get_engine()
    with engine.connect() as conn:
        present = {int(r[0]) for r in conn.execute(text("SELECT id FROM job_offers"))}
    ids, vectors = em.load_cache()
    keep = [i for i, o in enumerate(ids) if int(o) in present]
    print(f"{len(keep)} vecteurs à recopier sur {len(ids)} dans le cache ({len(ids) - len(keep)} sans offre en base : ignorés)")
    for start in range(0, len(keep), 1000):
        part = keep[start:start + 1000]
        em.save_embeddings(engine, [int(ids[i]) for i in part], vectors[part])
        print(f"  {min(start + 1000, len(keep))}/{len(keep)}")
    with engine.connect() as conn:
        print("offer_embeddings contient maintenant", conn.execute(text("SELECT COUNT(*) FROM offer_embeddings")).scalar(), "lignes")


def main(argv=None):
    """Point d'entrée des commandes `check` et `embeddings` de réparation des données des offres.

    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    parser = argparse.ArgumentParser(description="Réparation des données des offres")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check").set_defaults(func=cmd_check)
    sub.add_parser("embeddings").set_defaults(func=cmd_embeddings)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
