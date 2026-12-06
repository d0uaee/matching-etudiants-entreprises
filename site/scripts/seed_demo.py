"""
Données de démonstration — plateforme matching étudiants-entreprises.

Usage (depuis le dossier site/) :
    python scripts/seed_demo.py

Crée (ou réinitialise) un jeu de données minimal pour la démo :
  - 1 administrateur
  - 2 entreprises avec profils et offres publiées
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
            target="emploi", city="Paris", level=2,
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
