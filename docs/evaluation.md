# Évaluation du moteur de recommandation

## Méthodologie

- **Jeu de test** : 20 profils annotés manuellement (jamais utilisés pour régler les poids)
- **Jugements** : 0 = non pertinent · 1 = possible · 2 = à postuler tout de suite
- **Annotateurs** : 2 personnes, notes moyennées
- **Intervalle de confiance** : bootstrap à 95 % (2 000 ré-échantillonnages)

## Résultats sur les profils de test

| Système | P@5 | P@5 strict | nDCG@5 | nDCG@10 | Couverture@10 | Diversité |
|---------|-----|-----------|--------|---------|--------------|-----------|
| B1 — BM25 | 0.84 | 0.50 | 0.684 [0.546–0.812] | 0.693 | 0.98 | 0.144 |
| B2 — Compétences | 0.67 | 0.33 | 0.516 [0.384–0.647] | 0.503 | 0.855 | 0.157 |
| B3 — Sémantique | 0.93 | 0.73 | 0.838 [0.752–0.917] | 0.825 | 0.995 | 0.110 |
| FUS — RRF | 0.86 | 0.58 | 0.738 [0.610–0.848] | 0.739 | 0.970 | 0.130 |
| S1 — Composite | 0.91 | 0.77 | 0.843 [0.728–0.943] | 0.846 | 1.000 | 0.126 |
| **S1+MMR** | **0.91** | **0.77** | **0.851** [0.739–0.946] | 0.832 | 1.000 | **0.143** |

*P@5 strict = part des 5 premières offres notées 2 (« à postuler tout de suite »)*

## Comparaisons par profil (nDCG@5)

| Comparaison | Différence | IC 95 % | Verdict |
|-------------|-----------|---------|---------|
| S1 − FUS | +0.105 | [0.031–0.179] | net |
| S1 − B3 | +0.005 | [−0.063–0.072] | non concluant |
| S1+MMR − S1 | +0.008 | [−0.015–0.030] | non concluant |
| FUS − B3 | −0.100 | [−0.172–−0.028] | net |

!!! note "Lecture"
    S1 est **significativement meilleur** que FUS (+10.5 points nDCG@5). La diversification MMR n'améliore pas le nDCG mais augmente la diversité des titres (8.0 vs 7.75 titres distincts).

## Définitions des métriques

**P@5** : parmi les 5 premières offres recommandées, quelle proportion est pertinente (note ≥ 1) ?

**nDCG@k** : qualité du classement — une bonne offre en position 1 compte plus qu'en position 5. 1.0 = classement idéal.

```
nDCG@k = DCG@k / IDCG@k
DCG@k  = Σ gain_i / log2(i+1)
```

**Couverture@10** : proportion des 10 premières offres qui ont un jugement. Si < 1, les offres non jugées comptent 0, ce qui pénalise le système.
