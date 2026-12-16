"""
Données de démonstration — plateforme matching étudiants-entreprises.

Usage (depuis le dossier site/) :
    python scripts/seed_demo.py

Crée (ou réinitialise) un jeu de données pour la démo :
  - 1 administrateur
  - 2 entreprises avec profils et 28 offres publiées
  - 3 candidats avec profils complets
  - Quelques candidatures

Le script est idempotent : il supprime d'abord les données de démo
(reconnues par l'email @demo-ensam.ma) avant de les réinsérer.
"""

import os
import sys

# Permet d'importer app depuis scripts/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("SECRET_KEY", "cle-demo-locale")

from dotenv import load_dotenv
load_dotenv()

from werkzeug.security import generate_password_hash
from app import create_app
from app.db import execute, query_one

DOMAIN = "@demo-ensam.ma"

USERS = [
    # (email, mot_de_passe, role)
    ("admin" + DOMAIN,       "Admin2024!",      "admin"),
    ("techcorp" + DOMAIN,    "TechCorp2024!",   "entreprise"),
    ("datastudio" + DOMAIN,  "DataStudio2024!", "entreprise"),
    ("alice" + DOMAIN,       "Alice2024!",      "candidat"),
    ("brahim" + DOMAIN,      "Brahim2024!",     "candidat"),
    ("celine" + DOMAIN,      "Celine2024!",     "candidat"),
]


def _cleanup():
    print("Nettoyage des données de démo existantes…")
    # Emails de démo
    emails = [u[0] for u in USERS]
    for email in emails:
        execute("DELETE FROM users WHERE email = :e", e=email)
    execute(
        "DELETE FROM job_offers WHERE source = 'plateforme' "
        "AND external_id LIKE 'DEMO_%'"
    )


def _create_user(email, password, role):
    execute(
        "INSERT INTO users (email, password_hash, role, email_verified, is_active) "
        "VALUES (:e, :h, :r, 1, 1)",
        e=email, h=generate_password_hash(password), r=role,
    )
    return query_one("SELECT id FROM users WHERE email = :e", e=email)["id"]


def _seed_entreprises(uid_tech, uid_data):
    # TechCorp
    execute(
        "INSERT INTO companies (user_id, name, sector, size_range, city, country, "
        "description, verified) VALUES (:uid, :n, :s, :sz, :c, :co, :d, 1)",
        uid=uid_tech,
        n="TechCorp Solutions",
        s="Technologies de l'information",
        sz="51-200",
        c="Casablanca",
        co="Maroc",
        d="Éditeur de logiciels spécialisé en solutions cloud et data engineering.",
    )
    cid_tech = query_one("SELECT id FROM companies WHERE user_id = :uid", uid=uid_tech)["id"]

    # DataStudio
    execute(
        "INSERT INTO companies (user_id, name, sector, size_range, city, country, "
        "description, verified) VALUES (:uid, :n, :s, :sz, :c, :co, :d, 1)",
        uid=uid_data,
        n="DataStudio Maroc",
        s="Intelligence artificielle",
        sz="11-50",
        c="Rabat",
        co="Maroc",
        d="Cabinet de conseil en data science et machine learning pour les PME marocaines.",
    )
    cid_data = query_one("SELECT id FROM companies WHERE user_id = :uid", uid=uid_data)["id"]

    return cid_tech, cid_data


def _seed_offres(cid_tech, cid_data):
    offres = [
        # ── Offres existantes ──────────────────────────────────────────────
        dict(
            ext="DEMO_TECH_01", cid=cid_tech, cname="TechCorp Solutions",
            title="Stage développeur Python / Django",
            desc=(
                "Vous rejoindrez l'équipe backend pour développer et maintenir "
                "des APIs REST en Python/Django. Compétences souhaitées : Python, "
                "Django, PostgreSQL, Git, Docker. Niveau requis : étudiant en "
                "dernière année d'école d'ingénieurs."
            ),
            contract="stage", city="Casablanca", remote="hybride", level=0,
        ),
        dict(
            ext="DEMO_TECH_02", cid=cid_tech, cname="TechCorp Solutions",
            title="Alternance ingénieur cloud (AWS / Azure)",
            desc=(
                "Mission : déploiement et supervision d'infrastructures cloud. "
                "Compétences : AWS ou Azure, Terraform, CI/CD, Linux. "
                "Profil alternant en cycle ingénieur ou master."
            ),
            contract="alternance", city="Casablanca", remote="non", level=1,
        ),
        dict(
            ext="DEMO_DATA_01", cid=cid_data, cname="DataStudio Maroc",
            title="Stage data scientist — NLP et recommandation",
            desc=(
                "Vous travaillerez sur des modèles de NLP et de recommandation "
                "appliqués aux offres d'emploi. Compétences : Python, scikit-learn, "
                "PyTorch ou TensorFlow, SQL, pandas. Stage de 4 à 6 mois."
            ),
            contract="stage", city="Rabat", remote="oui", level=0,
        ),
        dict(
            ext="DEMO_DATA_02", cid=cid_data, cname="DataStudio Maroc",
            title="CDI data engineer — pipeline de données",
            desc=(
                "Construction et maintenance de pipelines de données (ETL) sur "
                "des volumes importants. Compétences : Python, Spark, Airflow, "
                "SQL, cloud (GCP ou AWS). 2 ans d'expérience minimum."
            ),
            contract="CDI", city="Rabat", remote="hybride", level=2,
        ),

        # ── TechCorp Solutions — nouvelles offres ─────────────────────────
        dict(
            ext="DEMO_TECH_03", cid=cid_tech, cname="TechCorp Solutions",
            title="Stage développeur React / frontend",
            desc=(
                "Intégration et développement d'interfaces utilisateur modernes "
                "avec React et TypeScript. Compétences : JavaScript, React, HTML/CSS, "
                "Git, notions d'API REST. Étudiant bac+4 ou bac+5."
            ),
            contract="stage", city="Casablanca", remote="hybride", level=0,
        ),
        dict(
            ext="DEMO_TECH_04", cid=cid_tech, cname="TechCorp Solutions",
            title="Stage DevOps / CI-CD",
            desc=(
                "Automatisation des pipelines de déploiement et supervision des "
                "environnements. Compétences : Docker, Kubernetes, Jenkins ou GitLab CI, "
                "Linux, Python ou Bash. Stage de fin d'études."
            ),
            contract="stage", city="Casablanca", remote="non", level=0,
        ),
        dict(
            ext="DEMO_TECH_05", cid=cid_tech, cname="TechCorp Solutions",
            title="Alternance ingénieur sécurité informatique",
            desc=(
                "Participation aux audits de sécurité, analyse de vulnérabilités et "
                "mise en place de politiques de cybersécurité. Compétences : réseaux, "
                "cryptographie, OWASP, outils de pentesting. Alternance 1 an."
            ),
            contract="alternance", city="Casablanca", remote="non", level=1,
        ),
        dict(
            ext="DEMO_TECH_06", cid=cid_tech, cname="TechCorp Solutions",
            title="Alternance développeur fullstack Node.js / Vue.js",
            desc=(
                "Développement de fonctionnalités sur une application SaaS en Node.js "
                "côté serveur et Vue.js côté client. Compétences : JavaScript, "
                "Node.js, Vue.js, MongoDB, Git. Profil alternant bac+4/5."
            ),
            contract="alternance", city="Casablanca", remote="hybride", level=1,
        ),
        dict(
            ext="DEMO_TECH_07", cid=cid_tech, cname="TechCorp Solutions",
            title="CDD développeur Java / Spring Boot",
            desc=(
                "Développement de microservices en Java avec Spring Boot et "
                "intégration dans une architecture cloud. Compétences : Java, "
                "Spring Boot, REST, SQL, Docker. Contrat de 6 mois renouvelable."
            ),
            contract="CDD", city="Casablanca", remote="hybride", level=1,
        ),
        dict(
            ext="DEMO_TECH_08", cid=cid_tech, cname="TechCorp Solutions",
            title="CDI architecte cloud senior",
            desc=(
                "Conception et pilotage de l'architecture cloud multi-cloud de "
                "l'entreprise. Compétences : AWS, Azure, GCP, Terraform, Kubernetes, "
                "DevSecOps. Minimum 5 ans d'expérience."
            ),
            contract="CDI", city="Casablanca", remote="oui", level=2,
        ),
        dict(
            ext="DEMO_TECH_09", cid=cid_tech, cname="TechCorp Solutions",
            title="Stage test logiciel / assurance qualité",
            desc=(
                "Conception et exécution de plans de tests (fonctionnels, "
                "automatisés) sur des applications web. Compétences : Python ou Java, "
                "Selenium, Pytest, Jira, méthodes agiles. Stage 4 à 6 mois."
            ),
            contract="stage", city="Casablanca", remote="hybride", level=0,
        ),
        dict(
            ext="DEMO_TECH_10", cid=cid_tech, cname="TechCorp Solutions",
            title="Alternance administrateur systèmes et réseaux",
            desc=(
                "Administration des serveurs Linux, supervision réseau et support "
                "technique niveau 2. Compétences : Linux, Bash, TCP/IP, VLAN, "
                "virtualisation VMware. Alternant en école d'ingénieurs ou BTS."
            ),
            contract="alternance", city="Casablanca", remote="non", level=1,
        ),
        dict(
            ext="DEMO_TECH_11", cid=cid_tech, cname="TechCorp Solutions",
            title="Stage développeur mobile Flutter",
            desc=(
                "Développement d'une application mobile cross-platform avec Flutter "
                "et intégration d'APIs. Compétences : Flutter, Dart, API REST, "
                "Firebase, Git. Étudiant bac+4/5 en informatique."
            ),
            contract="stage", city="Casablanca", remote="hybride", level=0,
        ),
        dict(
            ext="DEMO_TECH_12", cid=cid_tech, cname="TechCorp Solutions",
            title="CDI ingénieur machine learning",
            desc=(
                "Conception et déploiement de modèles de machine learning en production. "
                "Compétences : Python, scikit-learn, TensorFlow ou PyTorch, MLflow, "
                "SQL, Docker. Profil bac+5 avec 2 ans d'expérience en ML."
            ),
            contract="CDI", city="Casablanca", remote="hybride", level=2,
        ),

        # ── DataStudio Maroc — nouvelles offres ───────────────────────────
        dict(
            ext="DEMO_DATA_03", cid=cid_data, cname="DataStudio Maroc",
            title="Stage data analyst — visualisation et reporting",
            desc=(
                "Analyse de données clients et construction de tableaux de bord "
                "interactifs. Compétences : Python, pandas, SQL, Power BI ou Tableau, "
                "statistiques descriptives. Stage de fin d'études."
            ),
            contract="stage", city="Rabat", remote="hybride", level=0,
        ),
        dict(
            ext="DEMO_DATA_04", cid=cid_data, cname="DataStudio Maroc",
            title="Alternance ingénieur NLP / traitement du langage",
            desc=(
                "Développement de modèles de traitement automatique du langage naturel "
                "pour des clients dans la finance et l'assurance. Compétences : Python, "
                "spaCy, transformers (BERT, CamemBERT), SQL. Alternant master IA."
            ),
            contract="alternance", city="Rabat", remote="oui", level=1,
        ),
        dict(
            ext="DEMO_DATA_05", cid=cid_data, cname="DataStudio Maroc",
            title="CDI lead data scientist",
            desc=(
                "Encadrement d'une équipe de data scientists et pilotage des projets "
                "ML de bout en bout. Compétences : Python, machine learning, NLP, "
                "gestion de projet, communication. 5 ans d'expérience minimum."
            ),
            contract="CDI", city="Rabat", remote="oui", level=2,
        ),
        dict(
            ext="DEMO_DATA_06", cid=cid_data, cname="DataStudio Maroc",
            title="Stage vision par ordinateur (computer vision)",
            desc=(
                "Développement de modèles de détection et classification d'images "
                "pour des applications industrielles. Compétences : Python, OpenCV, "
                "PyTorch, réseaux convolutifs (CNN), pandas. Stage 6 mois."
            ),
            contract="stage", city="Rabat", remote="hybride", level=0,
        ),
        dict(
            ext="DEMO_DATA_07", cid=cid_data, cname="DataStudio Maroc",
            title="Alternance data scientist junior",
            desc=(
                "Participation au développement de modèles prédictifs pour la "
                "détection d'anomalies et la recommandation. Compétences : Python, "
                "scikit-learn, pandas, SQL, statistiques. Alternant bac+4/5."
            ),
            contract="alternance", city="Rabat", remote="hybride", level=1,
        ),
        dict(
            ext="DEMO_DATA_08", cid=cid_data, cname="DataStudio Maroc",
            title="Stage deep learning — génération de texte",
            desc=(
                "Exploration et fine-tuning de modèles de langue (LLM) pour des "
                "cas d'usage métiers. Compétences : Python, PyTorch, Hugging Face, "
                "transformers, GPU computing. Stage de recherche 4 à 6 mois."
            ),
            contract="stage", city="Rabat", remote="oui", level=0,
        ),
        dict(
            ext="DEMO_DATA_09", cid=cid_data, cname="DataStudio Maroc",
            title="CDI ingénieur MLOps",
            desc=(
                "Mise en place et maintenance de la plateforme MLOps : orchestration "
                "des expériences, déploiement de modèles, monitoring en production. "
                "Compétences : Python, MLflow, Airflow, Docker, Kubernetes, cloud. "
                "3 ans d'expérience en data engineering ou MLOps."
            ),
            contract="CDI", city="Rabat", remote="hybride", level=2,
        ),
        dict(
            ext="DEMO_DATA_10", cid=cid_data, cname="DataStudio Maroc",
            title="Alternance ingénieur data / ETL",
            desc=(
                "Construction de pipelines ETL, intégration de sources hétérogènes "
                "et alimentation d'entrepôts de données. Compétences : Python, SQL, "
                "dbt, Airflow, cloud (AWS ou GCP). Alternant en cycle ingénieur."
            ),
            contract="alternance", city="Rabat", remote="oui", level=1,
        ),
        dict(
            ext="DEMO_DATA_11", cid=cid_data, cname="DataStudio Maroc",
            title="CDD consultant BI / Power BI",
            desc=(
                "Conception et déploiement de rapports et tableaux de bord Power BI "
                "pour des clients grands comptes. Compétences : Power BI, DAX, SQL, "
                "modélisation dimensionnelle, communication. 1 à 3 ans d'expérience."
            ),
            contract="CDD", city="Casablanca", remote="hybride", level=1,
        ),
        dict(
            ext="DEMO_DATA_12", cid=cid_data, cname="DataStudio Maroc",
            title="Stage recherche en intelligence artificielle",
            desc=(
                "Stage de recherche sur les méthodes d'apprentissage par renforcement "
                "et leur application à l'optimisation de systèmes. Compétences : "
                "Python, mathématiques (algèbre linéaire, probabilités), PyTorch, "
                "lecture d'articles scientifiques. Master 2 ou école d'ingénieurs."
            ),
            contract="stage", city="Rabat", remote="oui", level=0,
        ),
    ]

    ids = []
    for o in offres:
        execute(
            """
            INSERT INTO job_offers
                (source, external_id, company_id, company_name, title, description,
                 contract, city, remote, level_num, status, listed_at)
            VALUES ('plateforme', :ext, :cid, :cname, :title, :desc,
                    :contract, :city, :remote, :level, 'publiee', NOW())
            """,
            ext=o["ext"], cid=o["cid"], cname=o["cname"],
            title=o["title"], desc=o["desc"],
            contract=o["contract"], city=o["city"],
            remote=o["remote"], level=o["level"],
        )
        oid = query_one(
            "SELECT id FROM job_offers WHERE external_id = :e", e=o["ext"]
        )["id"]
        ids.append(oid)
        print(f"  Offre créée : {o['title']}")
    return ids


def _seed_candidats(uid_alice, uid_brahim, uid_celine):
    profils = [
        dict(
            uid=uid_alice, name="Alice Bennani",
            target="stage", city="Casablanca", level=0,
            summary=(
                "Étudiante en 4e année à l'ENSAM Meknès, spécialité informatique. "
                "Passionnée par le développement web et la data science."
            ),
            langues=[("fr", 6), ("en", 5), ("ar", 6)],
            exps=[
                dict(kind="formation", title="Cycle ingénieur informatique",
                     org="ENSAM Meknès", start="2022-09-01", end=None,
                     desc="Spécialité génie logiciel et systèmes d'information."),
                dict(kind="projet", title="Plateforme de recommandation d'offres",
                     org="Projet académique", start="2026-09-01", end=None,
                     desc="Développement d'un site Flask avec moteur de recommandation."),
            ],
        ),
        dict(
            uid=uid_brahim, name="Brahim Alaoui",
            target="alternance", city="Rabat", level=1,
            summary=(
                "Ingénieur junior en data engineering, 1 an d'expérience. "
                "Maîtrise des outils Python, SQL, et cloud AWS."
            ),
            langues=[("fr", 6), ("en", 4)],
            exps=[
                dict(kind="experience", title="Stage data engineer",
                     org="OCP Group", start="2025-07-01", end="2025-12-31",
                     desc="Construction de pipelines ETL sur AWS Glue et S3."),
                dict(kind="formation", title="Licence informatique",
                     org="Université Mohammed V", start="2020-09-01", end="2023-06-30",
                     desc="Spécialité systèmes et réseaux."),
            ],
        ),
        dict(
            uid=uid_celine, name="Céline Dupont",
            target="emploi", city="Casablanca", level=2,
            summary=(
                "Data scientist avec 3 ans d'expérience en NLP et machine learning. "
                "Spécialisée dans les modèles de traitement du langage naturel."
            ),
            langues=[("fr", 6), ("en", 6)],
            exps=[
                dict(kind="experience", title="Data scientist",
                     org="Société Générale", start="2023-01-01", end="2026-01-01",
                     desc="Développement de modèles NLP pour la détection de fraude."),
            ],
        ),
    ]

    pids = []
    for p in profils:
        execute(
            """
            INSERT INTO candidate_profiles
                (user_id, full_name, target_type, level_num, city, country,
                 summary, visibility, consent_at)
            VALUES (:uid, :name, :target, :level, :city, 'Maroc',
                    :summary, 'visible', NOW())
            """,
            uid=p["uid"], name=p["name"], target=p["target"],
            level=p["level"], city=p["city"], summary=p["summary"],
        )
        pid = query_one(
            "SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=p["uid"]
        )["id"]
        pids.append(pid)

        for lang_code, level_cecrl in p["langues"]:
            execute(
                "INSERT INTO profile_languages (profile_id, lang_code, level_cecrl) "
                "VALUES (:pid, :lc, :lv)",
                pid=pid, lc=lang_code, lv=level_cecrl,
            )

        for exp in p["exps"]:
            execute(
                """
                INSERT INTO profile_experiences
                    (profile_id, kind, title, organization, start_date, end_date, description)
                VALUES (:pid, :kind, :title, :org, :start, :end, :desc)
                """,
                pid=pid, kind=exp["kind"], title=exp["title"],
                org=exp["org"], start=exp["start"], end=exp["end"], desc=exp["desc"],
            )
        print(f"  Candidat créé : {p['name']}")
    return pids


def _seed_candidatures(pids, offer_ids):
    # Alice et Brahim postulent au stage Python
    for pid in pids[:2]:
        execute(
            "INSERT IGNORE INTO applications "
            "(profile_id, offer_id, message, status) "
            "VALUES (:pid, :oid, :msg, 'envoyee')",
            pid=pid, oid=offer_ids[0],
            msg="Je suis très intéressé(e) par cette opportunité et convaincu(e) de pouvoir apporter une contribution significative à votre équipe.",
        )
    # Céline postule au CDI data engineer
    execute(
        "INSERT IGNORE INTO applications "
        "(profile_id, offer_id, message, status) "
        "VALUES (:pid, :oid, :msg, 'vue')",
        pid=pids[2], oid=offer_ids[3],
        msg="Mon profil correspond exactement à vos besoins en data engineering.",
    )
    print("  Candidatures créées.")


def main():
    app = create_app()
    with app.app_context():
        _cleanup()
        print("\nCréation des utilisateurs…")
        uids = {}
        for email, pwd, role in USERS:
            uid = _create_user(email, pwd, role)
            uids[email] = uid
            print(f"  {role:12} {email}  →  mdp : {pwd}")

        print("\nCréation des profils entreprises…")
        cid_tech, cid_data = _seed_entreprises(
            uids["techcorp" + DOMAIN], uids["datastudio" + DOMAIN]
        )

        print("\nCréation des offres…")
        offer_ids = _seed_offres(cid_tech, cid_data)

        print("\nCréation des profils candidats…")
        pids = _seed_candidats(
            uids["alice" + DOMAIN],
            uids["brahim" + DOMAIN],
            uids["celine" + DOMAIN],
        )

        print("\nCréation des candidatures…")
        _seed_candidatures(pids, offer_ids)

        print("\n✓ Données de démo insérées avec succès !")
        print("\n── Comptes disponibles ──────────────────────────────")
        for email, pwd, role in USERS:
            print(f"  {role:12}  {email}   mdp : {pwd}")
        print("─────────────────────────────────────────────────────")


if __name__ == "__main__":
    main()
