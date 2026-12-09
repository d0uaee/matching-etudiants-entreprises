from flask import render_template, redirect, url_for, flash, request, current_app
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash
from app.auth import bp
from app.auth.forms import (
    RegistrationForm,
    LoginForm,
    ResetPasswordRequestForm,
    ResetPasswordForm,
)
from app.auth.models import User
from app.db import query_one, execute
from app.security import generate_token, verify_token
from app import limiter
from app.email import envoyer_verification, envoyer_reset_mot_de_passe


def _url_par_role(role):
    if role == "entreprise":
        return url_for("company.index")
    if role == "admin":
        return url_for("admin.index")
    return url_for("profile.index")


@bp.route("/inscription", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(_url_par_role(current_user.role))
    form = RegistrationForm()
    if form.validate_on_submit():
        execute(
            """
            INSERT INTO users (email, password_hash, role)
            VALUES (:email, :hash, :role)
            """,
            email=form.email.data.lower(),
            hash=generate_password_hash(form.password.data),
            role=form.role.data,
        )
        token = generate_token(form.email.data.lower(), salt="verify-email")
        verification_url = url_for("auth.verify_email", token=token, _external=True)
        try:
            envoyer_verification(form.email.data.lower(), verification_url)
        except Exception:
            current_app.logger.error("Échec envoi e-mail vérification à %s", form.email.data)
        flash(
            "Compte créé. Un e-mail de vérification vous a été envoyé.",
            "success",
        )
        return redirect(url_for("auth.login"))
    return render_template("auth/inscription.html", form=form)


@bp.route("/connexion", methods=["GET", "POST"])
@limiter.limit("20 per 15 minutes", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_url_par_role(current_user.role))
    form = LoginForm()
    if form.validate_on_submit():
        row = query_one(
            "SELECT * FROM users WHERE email = :email",
            email=form.email.data.lower(),
        )
        user = User(row) if row else None
        if user is None or not user.check_password(form.password.data):
            flash("Courriel ou mot de passe incorrect.", "danger")
            return render_template("auth/connexion.html", form=form)
        if not user.is_active:
            flash("Ce compte est désactivé. Contactez l'administration.", "danger")
            return render_template("auth/connexion.html", form=form)
        login_user(user, remember=form.remember_me.data)
        execute("UPDATE users SET last_login_at = NOW() WHERE id = :id", id=user.id)
        next_page = request.args.get("next")
        if not next_page or not next_page.startswith("/"):
            next_page = _url_par_role(user.role)
        return redirect(next_page)
    return render_template("auth/connexion.html", form=form)


@bp.route("/deconnexion")
@login_required
def logout():
    logout_user()
    flash("Vous êtes déconnecté(e).", "info")
    return redirect(url_for("main.index"))


@bp.route("/verifier/<token>")
def verify_email(token):
    email = verify_token(token, salt="verify-email", max_age=3600)
    if email is None:
        flash("Ce lien est invalide ou a expiré.", "danger")
        return redirect(url_for("auth.login"))
    execute(
        "UPDATE users SET email_verified = 1 WHERE email = :email",
        email=email,
    )
    flash("Adresse vérifiée. Vous pouvez vous connecter.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/reinitialiser", methods=["GET", "POST"])
def reset_password_request():
    form = ResetPasswordRequestForm()
    if form.validate_on_submit():
        row = query_one(
            "SELECT email FROM users WHERE email = :email",
            email=form.email.data.lower(),
        )
        if row:
            token = generate_token(form.email.data.lower(), salt="reset-password")
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            try:
                envoyer_reset_mot_de_passe(form.email.data.lower(), reset_url)
            except Exception:
                current_app.logger.error("Échec envoi e-mail reset à %s", form.email.data)
        # Même message que l'email existe ou non (ne pas révéler les comptes)
        flash(
            "Si cette adresse est enregistrée, vous recevrez un lien "
            "(affiché dans la console pour l'instant).",
            "info",
        )
        return redirect(url_for("auth.login"))
    return render_template("auth/reinitialiser.html", form=form)


@bp.route("/reinitialiser/<token>", methods=["GET", "POST"])
def reset_password(token):
    email = verify_token(token, salt="reset-password", max_age=3600)
    if email is None:
        flash("Ce lien est invalide ou a expiré.", "danger")
        return redirect(url_for("auth.reset_password_request"))
    form = ResetPasswordForm()
    if form.validate_on_submit():
        execute(
            "UPDATE users SET password_hash = :hash WHERE email = :email",
            hash=generate_password_hash(form.password.data),
            email=email,
        )
        flash("Mot de passe mis à jour. Connectez-vous.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reinitialiser_confirmer.html", form=form)
