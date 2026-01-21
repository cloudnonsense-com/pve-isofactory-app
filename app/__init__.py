from flask import Flask
from app.config import Config

def create_app():
    """Flask application factory."""
    app = Flask(__name__)
    app.config.from_object(Config)

    # Set secret key for session support
    app.secret_key = Config.SECRET_KEY

    # Validate authentication configuration
    Config.validate_auth_config()

    # Ensure directories exist
    Config.ensure_directories()

    # Register routes
    from app.main import bp as main_bp
    app.register_blueprint(main_bp)

    return app
