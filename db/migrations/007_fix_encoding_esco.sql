-- Migration 007 : corrige l'encodage CP850→UTF-8 dans occupations_ref et skills_ref
-- Contexte : les CSV ESCO ont été importés avec le décodage CP850 au lieu d'UTF-8,
-- ce qui a produit des caractères bizarres (ex. 'données' → 'donn├®es').
-- Ce script corrige les lignes affectées via la fonction CONVERT de MySQL.
-- Auteur : Chaîne A (Adama). À relire par Chaîne B avant application.

-- occupations_ref : label_fr
UPDATE occupations_ref
SET label_fr = CONVERT(CAST(CONVERT(label_fr USING cp850) AS BINARY) USING utf8mb4)
WHERE label_fr REGEXP '[├┤┬┐╗╚╝╣║╔╬╠═╦╩╤╧╢╟╞╡╪╫]'
   OR label_fr LIKE '%├%' OR label_fr LIKE '%╔%' OR label_fr LIKE '%ÔÇÖÖ%';

-- occupations_ref : label_en
UPDATE occupations_ref
SET label_en = CONVERT(CAST(CONVERT(label_en USING cp850) AS BINARY) USING utf8mb4)
WHERE label_en REGEXP '[├┤┬┐╗╚╝╣║╔╬╠═╦╩╤╧╢╟╞╡╪╫]'
   OR label_en LIKE '%├%';

-- skills_ref : label_fr
UPDATE skills_ref
SET label_fr = CONVERT(CAST(CONVERT(label_fr USING cp850) AS BINARY) USING utf8mb4)
WHERE label_fr LIKE '%├%';

-- skills_ref : label_en
UPDATE skills_ref
SET label_en = CONVERT(CAST(CONVERT(label_en USING cp850) AS BINARY) USING utf8mb4)
WHERE label_en LIKE '%├%';
