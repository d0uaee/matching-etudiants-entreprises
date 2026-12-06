from flask import current_app, render_template
from flask_mail import Message
from app import mail


def _send(subject, recipients, text_body, html_body=None):
    msg = Message(subject, recipients=recipients)
    msg.body = text_body
    if html_body:
        msg.html = html_body
    try:
        mail.send(msg)
    except Exception as exc:
        current_app.logger.error("Échec envoi e-mail à %s : %s", recipients, exc)
        raise


def envoyer_verification(email, url):
    _send(
        subject="Vérifiez votre adresse — Matching ENSAM",
        recipients=[email],
        text_body=render_template("email/verification.txt", url=url),
        html_body=render_template("email/verification.html", url=url),
    )


def envoyer_reset_mot_de_passe(email, url):
    _send(
        subject="Réinitialisation de votre mot de passe — Matching ENSAM",
        recipients=[email],
        text_body=render_template("email/reset_mdp.txt", url=url),
        html_body=render_template("email/reset_mdp.html", url=url),
    )
