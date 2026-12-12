import click
from flask import current_app
from flask_mail import Message
from app.db import execute, query_all, query_one
from app.recherche import condition_mots_cles


def register_commands(app):
    app.cli.add_command(expire_offers)
    app.cli.add_command(send_notifications)
    app.cli.add_command(send_alerts)
    app.cli.add_command(seed_demo)


@click.command("expire-offers")
def expire_offers():
    """Passe à 'expiree' les offres de la plateforme dont la date limite est dépassée."""
    result = execute(
        """
        UPDATE job_offers
           SET status = 'expiree'
         WHERE source = 'plateforme'
           AND status = 'publiee'
           AND deadline < CURDATE()
        """
    )
    click.echo(f"{result.rowcount} offre(s) expirée(s).")


@click.command("send-notifications")
def send_notifications():
    """Envoie les notifications en attente (implémenté à l'étape B9)."""
    click.echo("Commande send-notifications : implémentée à l'étape B9.")


@click.command("send-alerts")
@click.option("--frequency", default="all",
              type=click.Choice(["all", "immediate", "quotidienne"]),
              help="Fréquence des alertes à traiter.")
def send_alerts(frequency):
    """Vérifie les alertes actives et envoie les emails pour les nouvelles offres."""
    from app import create_app
    from flask_mail import Mail

    app = create_app()
    mail = Mail(app)

    with app.app_context():
        mail = Mail(current_app)

        where_freq = "" if frequency == "all" else "AND a.frequency = :freq"
        alerts = query_all(
            f"""
            SELECT a.*, cp.user_id, u.email AS user_email
              FROM alerts a
              JOIN candidate_profiles cp ON cp.id = a.profile_id
              JOIN users u ON u.id = cp.user_id
             WHERE a.active = 1 {where_freq}
            """,
            freq=frequency if frequency != "all" else None,
        )

        total_sent = 0
        for alert in alerts:
            # Cherche les offres correspondantes pas encore notifiées
            kw_clause = ""
            params = {"alert_id": alert["id"]}
            if alert["keywords"]:
                # Index FULLTEXT ft_offers (voir app/recherche.py)
                clause, kw_params = condition_mots_cles(alert["keywords"])
                kw_clause = "AND " + clause
                params.update(kw_params)
            if alert["contract"]:
                params["contract"] = alert["contract"]
            if alert["city"]:
                params["city"] = f"%{alert['city']}%"
            if alert["country"]:
                params["country"] = f"%{alert['country']}%"

            contract_clause = "AND jo.contract = :contract" if alert["contract"] else ""
            city_clause = "AND jo.city LIKE :city" if alert["city"] else ""
            country_clause = "AND jo.country LIKE :country" if alert["country"] else ""

            new_offers = query_all(
                f"""
                SELECT jo.id, jo.title, jo.company_name, jo.city, jo.contract, jo.source_url
                  FROM job_offers jo
                 WHERE jo.status = 'publiee'
                   {kw_clause}
                   {contract_clause}
                   {city_clause}
                   {country_clause}
                   AND jo.id NOT IN (
                       SELECT offer_id FROM notifications
                        WHERE alert_id = :alert_id
                   )
                 LIMIT 10
                """,
                **params,
            )

            if not new_offers:
                execute(
                    "UPDATE alerts SET last_checked_at = NOW() WHERE id = :id",
                    id=alert["id"],
                )
                continue

            # Compose et envoie l'email
            lines = [f"Bonjour,\n\nVotre alerte « {alert['name']} » a trouvé "
                     f"{len(new_offers)} nouvelle(s) offre(s) :\n"]
            for o in new_offers:
                lines.append(f"- {o['title']} chez {o['company_name'] or 'N/A'}"
                              f" ({o['city'] or ''} · {o['contract'] or ''})")
                if o["source_url"]:
                    lines.append(f"  {o['source_url']}")
            lines.append("\nBonne recherche !")

            msg = Message(
                subject=f"[Matching ENSAM] {len(new_offers)} offre(s) pour « {alert['name']} »",
                recipients=[alert["user_email"]],
                body="\n".join(lines),
            )
            try:
                mail.send(msg)
                # Crée les notifications et met à jour last_checked_at
                for o in new_offers:
                    execute(
                        """INSERT IGNORE INTO notifications (alert_id, offer_id, status, sent_at)
                           VALUES (:aid, :oid, 'sent', NOW())""",
                        aid=alert["id"], oid=o["id"],
                    )
                execute(
                    "UPDATE alerts SET last_checked_at = NOW() WHERE id = :id",
                    id=alert["id"],
                )
                total_sent += 1
                click.echo(f"  Email envoyé à {alert['user_email']} ({len(new_offers)} offre(s))")
            except Exception as exc:
                click.echo(f"  Erreur envoi à {alert['user_email']} : {exc}", err=True)

        click.echo(f"Terminé : {total_sent} email(s) envoyé(s) sur {len(alerts)} alerte(s) active(s).")


@click.command("seed-demo")
def seed_demo():
    """Insère les comptes et données de démonstration (alice, techcorp, admin + 3 offres)."""
    from werkzeug.security import generate_password_hash

    # --- Utilisateurs (créés seulement s'ils n'existent pas) ---
    if not query_one("SELECT id FROM users WHERE email='alice@demo-ensam.ma'"):
        execute(
            """INSERT INTO users (email, password_hash, role, email_verified, is_active)
               VALUES
                 ('alice@demo-ensam.ma',   :h_alice,   'candidat',   1, 1),
                 ('techcorp@demo-ensam.ma',:h_tech,    'entreprise', 1, 1),
                 ('admin@demo-ensam.ma',   :h_admin,   'admin',      1, 1)""",
            h_alice=generate_password_hash("Alice2024!"),
            h_tech=generate_password_hash("TechCorp2024!"),
            h_admin=generate_password_hash("Admin2024!"),
        )
        click.echo("  ✓ Comptes créés.")
    else:
        click.echo("  · Comptes déjà présents, ignorés.")

    alice_id = query_one("SELECT id FROM users WHERE email='alice@demo-ensam.ma'")["id"]
    tech_id  = query_one("SELECT id FROM users WHERE email='techcorp@demo-ensam.ma'")["id"]

    # --- Profil candidat Alice ---
    if not query_one("SELECT id FROM candidate_profiles WHERE user_id=:uid", uid=alice_id):
        execute(
            """INSERT INTO candidate_profiles
                 (user_id, full_name, target_type, level_num, city, country,
                  remote_pref, summary, visibility, needs_recompute)
               VALUES (:uid, 'Alice Dupont', 'stage', 1, 'Meknès', 'Maroc',
                       'hybride', 'Étudiante en 4A ENSAM passionnée par la data.', 'visible', 1)""",
            uid=alice_id,
        )
        click.echo("  ✓ Profil Alice créé.")

    # --- Entreprise TechCorp ---
    if not query_one("SELECT id FROM companies WHERE user_id=:uid", uid=tech_id):
        execute(
            """INSERT INTO companies (user_id, name, sector, city, country, verified)
               VALUES (:uid, 'TechCorp', 'Informatique', 'Casablanca', 'Maroc', 1)""",
            uid=tech_id,
        )
        click.echo("  ✓ Entreprise TechCorp créée.")

    comp_id = query_one("SELECT id FROM companies WHERE user_id=:uid", uid=tech_id)["id"]

    # --- Offres publiées ---
    nb_offres = query_one("SELECT COUNT(*) AS n FROM job_offers WHERE company_id=:cid", cid=comp_id)["n"]
    if nb_offres > 0:
        click.echo(f"  · {nb_offres} offre(s) déjà présente(s), ignorées.")
        click.echo("Seed terminé.")
        return
    offres = [
        ("Stage Data Scientist",
         "Rejoignez notre équipe data pour développer des modèles de recommandation "
         "avec Python, scikit-learn et SQL. Profil recherché : étudiant bac+4/5, "
         "maîtrise de pandas et matplotlib.",
         "stage", "hybride"),
        ("Développeur Back-end Python",
         "Développement d'APIs REST avec Flask et SQLAlchemy. Travail en équipe "
         "agile, CI/CD GitLab. Expérience avec MySQL appréciée.",
         "CDI", "non"),
        ("Alternance Machine Learning Engineer",
         "Participation à la conception et au déploiement de modèles NLP en production. "
         "Stack : Python, HuggingFace, Docker, MariaDB.",
         "alternance", "oui"),
    ]
    for title, desc, contract, remote in offres:
        execute(
            """INSERT INTO job_offers
                 (source, company_id, company_name, title, description,
                  contract, remote, country, city, status, needs_extraction)
               VALUES ('plateforme', :cid, 'TechCorp', :title, :desc,
                       :contract, :remote, 'Maroc', 'Casablanca', 'publiee', 0)""",
            cid=comp_id, title=title, desc=desc, contract=contract, remote=remote,
        )

    click.echo("  ✓ 3 offres publiées créées.")
    click.echo("Seed terminé.")
