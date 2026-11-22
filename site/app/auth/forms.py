from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SelectField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError
from app.db import query_one


class RegistrationForm(FlaskForm):
    email = StringField(
        "Adresse courriel",
        validators=[DataRequired(), Email(), Length(max=255)],
    )
    role = SelectField(
        "Je suis",
        choices=[
            ("candidat", "Candidat(e) cherchant un stage ou un emploi"),
            ("entreprise", "Entreprise souhaitant recruter"),
        ],
    )
    password = PasswordField(
        "Mot de passe",
        validators=[DataRequired(), Length(min=10, message="Au moins 10 caractères.")],
    )
    password2 = PasswordField(
        "Confirmer le mot de passe",
        validators=[
            DataRequired(),
            EqualTo("password", message="Les mots de passe ne correspondent pas."),
        ],
    )
    submit = SubmitField("Créer mon compte")

    def validate_email(self, field):
        row = query_one(
            "SELECT id FROM users WHERE email = :email",
            email=field.data.lower(),
        )
        if row:
            raise ValidationError("Cette adresse est déjà utilisée.")


class LoginForm(FlaskForm):
    email = StringField("Adresse courriel", validators=[DataRequired(), Email()])
    password = PasswordField("Mot de passe", validators=[DataRequired()])
    remember_me = BooleanField("Rester connecté(e)")
    submit = SubmitField("Se connecter")


class ResetPasswordRequestForm(FlaskForm):
    email = StringField("Adresse courriel", validators=[DataRequired(), Email()])
    submit = SubmitField("Envoyer le lien")


class ResetPasswordForm(FlaskForm):
    password = PasswordField(
        "Nouveau mot de passe",
        validators=[DataRequired(), Length(min=10, message="Au moins 10 caractères.")],
    )
    password2 = PasswordField(
        "Confirmer",
        validators=[
            DataRequired(),
            EqualTo("password", message="Les mots de passe ne correspondent pas."),
        ],
    )
    submit = SubmitField("Enregistrer le nouveau mot de passe")
