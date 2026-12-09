# Questionnaire SUS — Évaluation de l'utilisabilité
## Plateforme matching étudiants-entreprises

Projet 4A n°29, ENSAM Meknès — Pr. Hosni

> **Statut (08/12/2026) : protocole prêt, passation non réalisée.**
> Faute de temps avant la soutenance, le questionnaire n'a été rempli par aucun participant. Il n'existe donc **aucun score SUS** pour cette plateforme, et l'utilisabilité **n'a pas été validée par des utilisateurs**.
> Ce qui a été vérifié à la place, sans le remplacer : 30 scénarios de test manuels (`docs/scenarios_test.md`) et 147 tests automatiques. Ils montrent que les fonctions marchent, pas qu'elles sont faciles à utiliser.
> Suite prévue : faire passer ce protocole à au moins 5 étudiant(e)s de l'ENSAM, puis remplir le tableau de dépouillement ci-dessous.
> Le message du commit `aeaf970` (« 5 participants ») désigne la taille prévue du tableau, pas des participants réels.

---

## Instructions pour l'animateur

1. Faire réaliser à chaque participant les tâches suivantes avant de distribuer le questionnaire :
   - Créer un compte et compléter son profil candidat
   - Rechercher une offre de stage avec un filtre
   - Consulter ses recommandations
   - Créer une alerte email
2. Distribuer le questionnaire **après** la session, sans aide ni commentaire.
3. Rappeler que toutes les réponses sont anonymes.
4. Calculer le score SUS de chaque participant selon la méthode en fin de document.

---

## Fiche participant

**Participant n° :** ___  
**Date :** _______________  
**Profil :** ☐ Étudiant(e)  ☐ Enseignant(e)  ☐ Autre : _______________  
**Expérience avec les plateformes de recherche d'emploi :** ☐ Aucune  ☐ Faible  ☐ Moyenne  ☐ Élevée

---

## Questionnaire

Pour chaque affirmation, cochez la case qui correspond le mieux à votre opinion.

**Échelle :**  
1 = Pas du tout d'accord · 2 = Plutôt pas d'accord · 3 = Neutre · 4 = Plutôt d'accord · 5 = Tout à fait d'accord

---

**Q1.** Je pense que j'utiliserais volontiers cette plateforme régulièrement.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q2.** J'ai trouvé la plateforme inutilement complexe.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q3.** J'ai trouvé la plateforme facile à utiliser.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q4.** Je pense que j'aurais besoin de l'aide d'un technicien pour utiliser cette plateforme.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q5.** J'ai trouvé que les différentes fonctionnalités de la plateforme s'intégraient bien entre elles.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q6.** J'ai trouvé trop d'incohérences dans la plateforme.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q7.** J'imagine que la plupart des gens apprendraient à utiliser cette plateforme très rapidement.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q8.** J'ai trouvé la plateforme très lourde à utiliser.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q9.** Je me suis senti(e) en confiance en utilisant cette plateforme.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Q10.** J'ai dû apprendre beaucoup de choses avant de pouvoir utiliser correctement la plateforme.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ☐ | ☐ | ☐ | ☐ | ☐ |

---

**Commentaire libre (facultatif) :**

_______________________________________________

_______________________________________________

---

## Calcul du score SUS (réservé à l'animateur)

### Méthode

- **Questions impaires (Q1, Q3, Q5, Q7, Q9)** : contribution = réponse − 1
- **Questions paires (Q2, Q4, Q6, Q8, Q10)** : contribution = 5 − réponse
- **Score SUS** = somme des 10 contributions × 2,5 (max. 100)

### Tableau de dépouillement

| Participant | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | Q7 | Q8 | Q9 | Q10 | Score brut | Score SUS |
|-------------|----|----|----|----|----|----|----|----|----|----|-----------|-----------|
| P1 | | | | | | | | | | | | |
| P2 | | | | | | | | | | | | |
| P3 | | | | | | | | | | | | |
| P4 | | | | | | | | | | | | |
| P5 | | | | | | | | | | | | |
| **Moyenne** | | | | | | | | | | | | |

*Score brut = somme des contributions (0–40). Score SUS = score brut × 2,5.*

### Interprétation

| Score SUS | Niveau | Adjectif |
|-----------|--------|----------|
| ≥ 85 | A | Excellent |
| 72 – 84 | B | Bon |
| 52 – 71 | C | Acceptable |
| 25 – 51 | D | Médiocre |
| < 25 | F | Inacceptable |

### Résultat global

*Non réalisé à ce jour (voir le statut en tête du document) : le tableau ci-dessus est vide, aucun score n'est disponible.*

**Score SUS moyen :** _______ / 100  
**Niveau :** _______  
**Date :** _______________  
**Animateur(rice) :** _______________

---

*Référence : Brooke, J. (1996). SUS — A quick and dirty usability scale. Usability Evaluation in Industry, 189(194), 4–7.*
