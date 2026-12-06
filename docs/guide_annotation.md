# Guide d'annotation (une page)

**Question à se poser, pour chaque offre :** « Si ce profil me demandait conseil, que lui dirais-je ? »

| Note | Sens | Exemples |
|---|---|---|
| **2** | Je lui conseillerais de **postuler tout de suite**. | Même métier ou métier très proche, et il a la plupart des compétences demandées. |
| **1** | **Possible, mais avec un écart notable.** | Métier voisin, ou bon métier mais il manque une compétence importante, ou niveau un peu trop haut ou trop bas. |
| **0** | **Non** : autre métier, ou exigence hors de portée. | Infirmier pour une offre de développeur ; débutant pour un poste de directeur. |

## Règles
1. On juge le **métier et les compétences**, pas la ville. Le lieu ne compte comme éliminatoire que si le profil l'a déclaré tel (aucun profil de test ne le fait).
2. Le **niveau** compte : une offre « senior, 10 ans d'expérience » pour un profil débutant = 1 au mieux, 0 si l'écart est très grand.
3. Une compétence « souhaitée » manquante ne baisse pas la note ; une compétence « requise » manquante la baisse d'un cran.
4. Les entreprises ou le style de l'annonce ne comptent pas.
5. En cas de doute entre deux notes, prends la plus basse.
6. Environ 20 secondes par offre : ne lis que le titre, l'extrait et les compétences affichées.
7. **Juge dans l'ordre du fichier, sans chercher quel système a proposé l'offre.** Ne regarde jamais `pool_key.csv`.

## Remplir
Ouvre `data/processed/eval/pool.csv` dans Excel, remplis la colonne `note` (0, 1 ou 2) et enregistre une copie sous `annotations_<ton_nom>.csv` dans le même dossier.
