# Indicateurs affichés par le site : score, confiance, explications

Ce document explique **comment le site présente** les chiffres écrits par le
moteur de recommandation dans la table `recommendations`. Le site ne calcule
aucun de ces chiffres : il les lit et les met en forme
(`site/app/templates/reco/index.html`).

## 1. Deux mesures distinctes

| | Score de correspondance | Niveau de confiance |
|---|---|---|
| Colonne | `recommendations.score` (0 à 1) | `recommendations.confidence` (0 à 1, peut être vide) |
| Calculé par | le moteur, en combinant plusieurs critères (métier visé, compétences, niveau, lieu, contrat, proximité de sens) | le moteur, `recsys/src/confidence.py` : probabilité calibrée que l'offre soit jugée pertinente |
| Sert à | **classer** les offres entre elles | dire **à quel point on peut s'y fier** |
| Affichage | anneau + pourcentage exact | 3 barres + libellé ; probabilité exacte au survol |

Les deux sont indépendantes : une offre peut avoir un score moyen (ex. 55 %) et une
confiance élevée (ex. 0,95). La page le dit dans la colonne « Lire vos recommandations ».

## 2. Seuils d'affichage

Ces seuils ne changent **ni le classement ni les valeurs** : ils choisissent seulement
la couleur et le libellé. Le pourcentage affiché est toujours la valeur exacte du moteur.

### Score de correspondance (`pct = arrondi(score × 100)`)

| Score | Libellé | Couleur |
|---|---|---|
| ≥ 60 % | Très bonne correspondance | turquoise |
| 40 à 59 % | Bonne correspondance | bleu |
| < 40 % | Correspondance partielle | gris |

**Pourquoi ces seuils.** Dans la base de démonstration, les scores vont de 25 % à 70 %
(requête `SELECT MIN(score), MAX(score) FROM recommendations`, décembre 2026). Le score
est une combinaison pondérée de critères : il n'atteint presque jamais 100 %, même pour
une très bonne offre. L'ancien seuil (vert à partir de 70 %) colorait presque toutes les
offres en orange, ce qui donnait une impression d'échec trompeuse. Les seuils 60 / 40
découpent l'intervalle réellement observé en trois niveaux lisibles.

À revoir si le moteur change d'échelle de score.

### Confiance

| Confiance | Libellé | Barres |
|---|---|---|
| ≥ 0,7 | confiance élevée | 3 barres turquoise |
| 0,4 à 0,69 | confiance moyenne | 2 barres orange |
| < 0,4 | confiance faible | 1 barre grise |
| vide | (rien n'est affiché) | |

Ces seuils sont ceux de la page d'origine (lot B-finale) ; la refonte ne les a pas changés.

## 3. « Pourquoi cette offre »

Le champ `recommendations.explanation` (JSON écrit par le moteur) contient :

- `reasons` : liste de critères `{feature, share, text}` ; `share` est la part du
  critère dans l'explication du score (les parts affichées somment à environ 100 %) ;
- `common_skills` : compétences du profil présentes dans l'offre ;
- `missing_skills` : compétences de l'offre absentes du profil.

Le site affiche les 3 premières raisons avec leur part, jusqu'à 6 compétences communes
et 4 compétences à acquérir (« +N » pour le reste). Aucun texte n'est ajouté ni inventé.

## 4. Indicateurs en haut de page

Comptés dans le template sur la liste affichée (20 offres au plus, hors offres rejetées) :

- **Offres recommandées** : nombre de cartes ;
- **Meilleure correspondance** : plus grand score de la liste ;
- **Confiance élevée** : nombre d'offres avec confiance ≥ 0,7, sur le nombre d'offres
  qui ont une confiance.
