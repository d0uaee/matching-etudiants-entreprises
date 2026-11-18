import click
from flask import current_app
from app.db import execute


def register_commands(app):
    app.cli.add_command(expire_offers)
    app.cli.add_command(send_notifications)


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
