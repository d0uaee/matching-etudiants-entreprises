# Table `corrections` : ce que le site doit écrire (pour Douae)

Une ligne par correction humaine. Le site fait des INSERT ; l'administrateur valide avec un UPDATE du statut.

| Cas côté interface | kind | action | colonnes à remplir |
| --- | --- | --- | --- |
| L'étudiant clique « pertinent » sur une recommandation | pertinence | pertinent | offer_id, profile_id, corrected_by, confidence_shown (le score affiché), engine_version |
| L'étudiant clique « pas pertinent » | pertinence | non_pertinent | idem |
| L'annotateur ajoute une compétence à une offre | skill_offre | ajouter | offer_id, skill_id, corrected_by |
| L'annotateur retire une compétence d'une offre | skill_offre | retirer | offer_id, skill_id, corrected_by |
| L'annotateur change le métier détecté | metier_offre | remplacer | offer_id, old_value, new_value, corrected_by |

- `status` vaut `en_attente` à l'insertion (valeur par défaut). L'admin passe à `validee` ou `rejetee` et remplit `reviewed_by` et `reviewed_at`.
- Seules les corrections `validee` servent au réentraînement.
- En plus de l'INSERT dans `corrections`, un clic « pas pertinent » écrit aussi un `rejet` dans `feedback_events` (déjà exclu du moteur) et met `needs_recompute = 1` sur le profil.
- Le score de confiance (`confidence_shown`) arrivera avec la colonne `confidence` de `recommendations` ; en attendant, laisser vide.
