import os
import logging
from flask import Flask, redirect, url_for
from config import Config
from models import db, User
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

# --- Audit Logger ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
audit_logger = logging.getLogger('lms.audit')

csrf = CSRFProtect()


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    # --- CSRF Protection (Fix #4) ---
    csrf.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))  # Fix #14: use session.get()

    # --- Security Headers (Fix #15) ---
    @app.after_request
    def set_security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; "
            "script-src 'self' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; "
            "font-src 'self' data: https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; "
            "img-src 'self' data:;"
        )
        return response

    # Register Blueprints
    from routes.auth import auth_bp
    from routes.books import books_bp
    from routes.members import members_bp
    from routes.transactions import transactions_bp
    from routes.reports import reports_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(books_bp)
    app.register_blueprint(members_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(reports_bp)

    # Root redirect to login/dashboard
    @app.route('/')
    def index():
        return redirect(url_for('auth.dashboard'))

    with app.app_context():
        db.create_all()

    return app


if __name__ == '__main__':
    app = create_app()
    # Fix #7: debug mode should only be enabled via environment variable
    debug_mode = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    app.run(debug=debug_mode, port=5001)
