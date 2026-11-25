from functools import wraps
from flask import abort, redirect, url_for
from flask_login import current_user
from itsdangerous import URLSafeTimedSerializer
from flask import current_app


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login"))
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapped
    return decorator


def generate_token(data, salt):
    s = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    return s.dumps(data, salt=salt)


def verify_token(token, salt, max_age=3600):
    s = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    try:
        return s.loads(token, salt=salt, max_age=max_age)
    except Exception:
        return None
