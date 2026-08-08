import os
import secrets


class Config:
    # --- Security: SECRET_KEY must be set via environment variable in production ---
    # Generate one with: python -c "import secrets; print(secrets.token_hex(32))"
    _secret_key = os.environ.get('SECRET_KEY')
    if not _secret_key:
        import sys
        if 'pytest' not in sys.modules and os.environ.get('FLASK_ENV') != 'testing':
            # In development, generate a temporary key and warn — never use a fixed fallback
            _secret_key = secrets.token_hex(32)
            import warnings
            warnings.warn(
                "WARNING: SECRET_KEY is not set. A temporary key has been generated for this "
                "session. Set SECRET_KEY as an environment variable for stable sessions and "
                "production deployments.", stacklevel=2
            )
    SECRET_KEY = _secret_key

    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///library.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- Security: Session cookie hardening ---
    SESSION_COOKIE_HTTPONLY = True   # Prevent JS access to session cookie
    SESSION_COOKIE_SAMESITE = 'Lax' # Mitigate CSRF via cookie
    # SESSION_COOKIE_SECURE = True   # Uncomment when serving over HTTPS
    PERMANENT_SESSION_LIFETIME = 3600  # 1 hour session timeout

    # --- Security: WTF CSRF ---
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600  # Token valid for 1 hour
