"""B5 — Alertes email : création, liste, suppression, activation/désactivation."""
from flask import render_template, redirect, url_for, flash, request, abort, current_app
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, SelectField, BooleanField
from wtforms.validators import DataRequired, Length, Optional

from app.alerts import bp
from app.db import query_one, query_all, execute
from app.security import role_required


# ---------------------------------------------------------------------------
# Formulaire
# ---------------------------------------------------------------------------

class AlertForm(FlaskForm):
    name     = StringField("Nom de l'alerte", validators=[DataRequired(), Length(max=100)])
    keywords = StringField("Mots-clés", validators=[Optional(), Length(max=255)])
    contract = SelectField("Type de contrat", choices=[
        ("", "Tous"),
        ("stage", "Stage"),
        ("alternance", "Alternance"),
        ("CDD", "CDD"),
        ("CDI", "CDI"),
        ("freelance", "Freelance"),
    ], validators=[Optional()])
    city     = StringField("Ville", validators=[Optional(), Length(max=120)])
    country  = StringField("Pays", validators=[Optional(), Length(max=100)])
    frequency = SelectField("Fréquence", choices=[
        ("quotidienne", "Quotidienne"),
        ("immediate", "Immédiate"),
    ])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_profile_id(user_id):
    row = query_one("SELECT id FROM candidate_profiles WHERE user_id = :uid", uid=user_id)
    return row["id"] if row else None


def _owns_alert(alert_id, profile_id):
    return query_one(
        "SELECT id FROM alerts WHERE id = :id AND profile_id = :pid",
        id=alert_id, pid=profile_id,
    ) is not None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route("/")
@login_required
@role_required("candidat")
def index():
    pid = _get_profile_id(current_user.id)
    if pid is None:
        flash("Profil introuvable.", "danger")
        return redirect(url_for("profile.index"))
    alerts = query_all(
        "SELECT * FROM alerts WHERE profile_id = :pid ORDER BY created_at DESC",
        pid=pid,
    )
    form = AlertForm()
    return render_template("alerts/index.html", alerts=alerts, form=form)


@bp.route("/creer", methods=["POST"])
@login_required
@role_required("candidat")
def creer():
    pid = _get_profile_id(current_user.id)
    if pid is None:
        flash("Profil introuvable.", "danger")
        return redirect(url_for("profile.index"))
    form = AlertForm()
    if not form.validate_on_submit():
        for errs in form.errors.values():
            for e in errs:
                flash(e, "danger")
        return redirect(url_for("alerts.index"))
    execute(
        """INSERT INTO alerts (profile_id, name, keywords, contract, city, country, frequency)
           VALUES (:pid, :name, :kw, :contract, :city, :country, :freq)""",
        pid=pid,
        name=form.name.data,
        kw=form.keywords.data or None,
        contract=form.contract.data or None,
        city=form.city.data or None,
        country=form.country.data or None,
        freq=form.frequency.data,
    )
    flash("Alerte créée.", "success")
    return redirect(url_for("alerts.index"))


@bp.route("/<int:alert_id>/supprimer", methods=["POST"])
@login_required
@role_required("candidat")
def supprimer(alert_id):
    pid = _get_profile_id(current_user.id)
    if pid is None or not _owns_alert(alert_id, pid):
        abort(404)
    execute("DELETE FROM alerts WHERE id = :id", id=alert_id)
    flash("Alerte supprimée.", "success")
    return redirect(url_for("alerts.index"))


@bp.route("/<int:alert_id>/toggle", methods=["POST"])
@login_required
@role_required("candidat")
def toggle(alert_id):
    pid = _get_profile_id(current_user.id)
    if pid is None or not _owns_alert(alert_id, pid):
        abort(404)
    execute(
        "UPDATE alerts SET active = NOT active WHERE id = :id",
        id=alert_id,
    )
    return redirect(url_for("alerts.index"))
