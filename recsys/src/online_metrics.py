"""A12 (retours) : que font vraiment les gens des listes ? Chiffres par version du moteur, lus dans `feedback_events`.

En simple
---------
Le site écrit un événement à chaque fois qu'une offre est affichée (impression, avec sa position), ouverte (vue), cliquée
vers l'extérieur (clic_externe), mise en favori, rejetée ou candidatée. Ce fichier compte, PAR VERSION du moteur :

  taux_vue_top5   : parmi les offres affichées aux positions 1 à 5, part qui a été ouverte ;
  taux_clic_top5  : idem pour le clic vers l'annonce ;
  taux_rejet      : parmi toutes les offres affichées, part rejetée ;
  favoris_nets    : favoris posés moins favoris retirés ;
  candidatures    : nombre de candidatures.

On compte des COUPLES (profil, offre) distincts : une offre réaffichée dix fois compte une fois. Chaque couple prend la version du
moteur de sa dernière impression (les autres événements n'ont pas toujours la version). Un événement sans impression connue est
compté à part (`sans_impression`).

Ces chiffres suivent la vie du système ; ils ne servent pas à réentraîner le modèle (version 1). Avec peu d'utilisateurs ils
restent des ordres de grandeur, pas des preuves.

Commande (depuis recsys/, fichier .env présent ; le compte app_reco doit avoir SELECT sur feedback_events) :
    python -m src.online_metrics          # affiche le tableau et écrit reports/online_metrics.csv
"""
import pandas as pd

import config

OUT_CSV = config.BASE_DIR / "reports" / "online_metrics.csv"
COLUMNS = ["version", "impressions", "impressions_top5", "taux_vue_top5", "taux_clic_top5", "taux_rejet", "favoris_nets",
           "candidatures"]


def _pairs(frame):
    return set(zip(frame["profile_id"], frame["offer_id"]))


def online_metrics(events):
    """DataFrame (une ligne par version du moteur) à partir d'un tableau d'événements.
    Colonnes attendues : profile_id, offer_id, event_type, position_shown, engine_version."""
    events = events.copy()
    imp = events[events["event_type"] == "impression"]
    if imp.empty:
        return pd.DataFrame(columns=COLUMNS), len(events)
    last = imp.sort_values("position_shown", na_position="last").drop_duplicates(["profile_id", "offer_id"], keep="last")
    version_of = {(p, o): (v if isinstance(v, str) and v else "inconnue")
                  for p, o, v in zip(last["profile_id"], last["offer_id"], last["engine_version"])}
    top5 = {(p, o) for p, o, pos in zip(last["profile_id"], last["offer_id"], last["position_shown"]) if pd.notna(pos) and pos <= 5}
    events["pair"] = list(zip(events["profile_id"], events["offer_id"]))
    known = events[events["pair"].isin(version_of)]
    unknown = len(events) - len(known)
    rows = []
    for version in sorted(set(version_of.values())):
        mine = {pair for pair, v in version_of.items() if v == version}
        mine5 = mine & top5
        by_type = {t: {pair for pair in known[known["event_type"] == t]["pair"] if pair in mine} for t in
                   ("vue", "clic_externe", "rejet", "favori", "retrait_favori", "candidature")}
        rows.append({"version": version, "impressions": len(mine), "impressions_top5": len(mine5),
                     "taux_vue_top5": len(by_type["vue"] & mine5) / len(mine5) if mine5 else float("nan"),
                     "taux_clic_top5": len(by_type["clic_externe"] & mine5) / len(mine5) if mine5 else float("nan"),
                     "taux_rejet": len(by_type["rejet"]) / len(mine),
                     "favoris_nets": len(by_type["favori"]) - len(by_type["retrait_favori"]),
                     "candidatures": len(by_type["candidature"])})
    return pd.DataFrame(rows, columns=COLUMNS), unknown


def main(argv=None):
    """Point d'entrée : lit feedback_events, affiche le tableau des mesures par version du moteur et l'écrit dans reports/online_metrics.csv.
    Args:
        argv: arguments de la ligne de commande (None = ceux de `sys.argv`).
    """
    from sqlalchemy import text
    from src.db import get_engine
    with get_engine().connect() as conn:
        events = pd.DataFrame(conn.execute(text("SELECT profile_id, offer_id, event_type, position_shown, engine_version "
                                                "FROM feedback_events")).all(),
                              columns=["profile_id", "offer_id", "event_type", "position_shown", "engine_version"])
    table, unknown = online_metrics(events)
    pd.set_option("display.width", 200)
    print(f"{len(events)} événements lus.")
    if table.empty:
        print("Aucune impression enregistrée : rien à calculer (le site doit écrire un événement 'impression' avec sa position).")
        return
    print(table.round(3).to_string(index=False))
    if unknown:
        print(f"\n{unknown} événement(s) sans impression connue (non comptés).")
    OUT_CSV.parent.mkdir(exist_ok=True)
    table.round(4).to_csv(OUT_CSV, index=False)
    print(f"\nÉcrit : {OUT_CSV}")


if __name__ == "__main__":
    main()
