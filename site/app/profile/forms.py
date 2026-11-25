from flask_wtf import FlaskForm
from wtforms import (
    StringField, SelectField, SelectMultipleField, TextAreaField,
    DateField, IntegerField, HiddenField, BooleanField, SubmitField,
    FieldList, FormField,
)
from wtforms.validators import Optional, Length, NumberRange, DataRequired


CECRL_CHOICES = [
    (1, "A1 – Débutant"),
    (2, "A2 – Élémentaire"),
    (3, "B1 – Intermédiaire"),
    (4, "B2 – Intermédiaire avancé"),
    (5, "C1 – Avancé"),
    (6, "C2 – Maîtrise"),
]

LEVEL_CHOICES = [
    ("", "— choisir —"),
    (0, "Étudiant"),
    (1, "Débutant (< 2 ans)"),
    (2, "Confirmé (2–5 ans)"),
    (3, "Senior (5–10 ans)"),
    (4, "Expert (> 10 ans)"),
]

REMOTE_CHOICES = [
    ("indifferent", "Peu importe"),
    ("oui", "Télétravail uniquement"),
    ("hybride", "Hybride"),
    ("non", "Présentiel uniquement"),
]

CONTRACT_CHOICES = [
    ("stage", "Stage"),
    ("alternance", "Alternance"),
    ("CDD", "CDD"),
    ("CDI", "CDI"),
    ("freelance", "Freelance"),
]


class LangueForm(FlaskForm):
    class Meta:
        csrf = False

    lang_code = StringField("Code langue (ex: fr, en, ar)", validators=[
        DataRequired(), Length(min=2, max=2)
    ])
    lang_label = StringField("Langue", validators=[DataRequired(), Length(max=50)])
    level_cecrl = SelectField("Niveau", choices=CECRL_CHOICES, coerce=int,
                              validators=[DataRequired()])


class ExperienceForm(FlaskForm):
    class Meta:
        csrf = False

    exp_id = HiddenField()
    kind = SelectField("Type", choices=[
        ("experience", "Expérience professionnelle"),
        ("projet", "Projet"),
        ("formation", "Formation"),
    ])
    title = StringField("Titre / Poste", validators=[DataRequired(), Length(max=255)])
    organization = StringField("Organisation / École", validators=[Optional(), Length(max=255)])
    start_date = DateField("Début", validators=[Optional()])
    end_date = DateField("Fin", validators=[Optional()])
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])


class ProfileForm(FlaskForm):
    # --- Identité ---
    full_name = StringField("Nom complet", validators=[Optional(), Length(max=150)])
    summary = TextAreaField("Résumé / Accroche", validators=[Optional(), Length(max=1000)])

    # --- Objectif ---
    target_type = SelectField("Je cherche", choices=[
        ("stage", "Un stage"),
        ("alternance", "Une alternance"),
        ("emploi", "Un emploi"),
    ])
    contract_prefs = SelectMultipleField("Types de contrat souhaités",
                                         choices=CONTRACT_CHOICES,
                                         validators=[Optional()])
    level_num = SelectField("Niveau d'expérience", choices=LEVEL_CHOICES,
                            coerce=lambda x: int(x) if x != "" else None,
                            validators=[Optional()])
    availability_date = DateField("Disponible à partir du", validators=[Optional()])

    # --- Localisation ---
    country = StringField("Pays", validators=[Optional(), Length(max=100)])
    city = StringField("Ville", validators=[Optional(), Length(max=120)])
    radius_km = IntegerField("Rayon (km)", validators=[
        Optional(), NumberRange(min=0, max=5000)
    ])
    remote_pref = SelectField("Télétravail", choices=REMOTE_CHOICES)

    # --- Visibilité ---
    visibility = SelectField("Visibilité du profil", choices=[
        ("prive", "Privé — seul(e) moi le vois"),
        ("visible", "Visible par les entreprises"),
    ])
    consent = BooleanField(
        "J'accepte que mon profil soit visible par les entreprises partenaires "
        "pour qu'elles puissent me contacter."
    )

    # Les compétences, langues et expériences sont gérées via des champs cachés JSON
    # pour permettre l'ajout/suppression dynamique côté JS
    skills_json = HiddenField()       # JSON : [{"skill_id": 1, "label": "...", "level": 3}]
    languages_json = HiddenField()    # JSON : [{"lang_code": "fr", "label": "Français", "level_cecrl": 5}]
    experiences_json = HiddenField()  # JSON : [{"exp_id": null, "kind": "...", ...}]

    # --- Métiers visés (cachés, gérés via JS) ---
    occupations_json = HiddenField()  # JSON : [{"occupation_id": 1, "label": "..."}]

    submit = SubmitField("Enregistrer le profil")


class DeleteAccountForm(FlaskForm):
    password = StringField("Mot de passe actuel", validators=[DataRequired()])
    submit = SubmitField("Supprimer définitivement mon compte")
