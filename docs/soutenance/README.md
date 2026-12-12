# Soutenance — Projet 4A n°29

**Plateforme de mise en relation étudiants-entreprises**  
ENSAM Meknès · Encadrant : Pr. Hosni · Décembre 2026

---

## Présentation interactive

Slides disponibles en ligne (Claude Artifact) :  
[https://claude.ai/artifact/5e2i6MGeD1FoVHx6ShfS7n](https://claude.ai/artifact/5e2i6MGeD1FoVHx6ShfS7n)

Sources locales : `deck.json` + `deck.css` + `slides/*.html`

---

## Plan des slides (13 diapositives)

| # | Fichier | Contenu |
|---|---------|---------|
| 1 | `slides/cover.html` | Page de titre |
| 2 | `slides/contexte.html` | Problème & approche |
| 3 | `slides/architecture.html` | Architecture Chaîne A / MariaDB / Chaîne B |
| 4 | `slides/uml-classes.html` | Diagramme de classes |
| 5 | `slides/uml-usecase.html` | Diagramme de cas d'utilisation |
| 6 | `slides/uml-activities.html` | Diagramme d'activités |
| 7 | `slides/uml-states.html` | Machine à états |
| 8 | `slides/uml-sequence.html` | Diagramme de séquence |
| 9 | `slides/chaine-a.html` | Chaîne A — pipeline de recommandation |
| 10 | `slides/chaine-b.html` | Chaîne B — application Flask |
| 11 | `slides/demo.html` | Transition démo |
| 12 | `slides/resultats.html` | Résultats : 48 044 offres, 31/31 tests |
| 13 | `slides/conclusion.html` | Conclusion & perspectives |

---

## Documents de référence

| Document | Emplacement |
|----------|-------------|
| Cahier des charges simplifié | [`../cahier_des_charges_simplifie.pdf`](../cahier_des_charges_simplifie.pdf) |
| Plan de recommandation (logique + contrat MySQL + étapes) | [`../plan_recommandation.pdf`](../plan_recommandation.pdf) |

---

## Rapports d'évaluation (Chaîne A)

Générés par les scripts Python de `recsys/` — disponibles dans `recsys/reports/` :

| Fichier | Contenu |
|---------|---------|
| `eval_final.csv` | Métriques finales P@5, nDCG@5 par système |
| `eval_par_profil.csv` | Évaluation par profil candidat |
| `eval_par_segment.csv` | Évaluation par segment |
| `ablations.csv` | Ablation study des composants |
| `annotations.csv` | Jugements manuels de pertinence |
| `extraction.csv` | Résultats extraction compétences |
| `latency.csv` | Mesures de latence |

---

## Résultats clés

| Système | P@5 | nDCG@5 |
|---------|-----|--------|
| B1 — BM25 | 0.84 | 0.684 |
| B3 — Embeddings | 0.93 | 0.838 |
| **S1+MMR** (final) | **0.91** | **0.851** |

Tests fonctionnels site : **31/31 scénarios validés**
