import os
import secrets
from pathlib import Path

class Config:
    """Application configuration."""

    # Directories
    ISO_CACHE_DIR = Path('/app/cache/isos')
    PROFILES_DIR = Path('/app/cache/profiles')
    OUTPUT_DIR = Path('/app/output')
    WORK_DIR = Path('/tmp/pve-build')

    # Default TOML template
    DEFAULT_TOML_PATH = Path('/app/default_answer.toml')

    # Authentication
    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
    APP_USERNAME = os.environ.get('APP_USERNAME', 'admin')
    APP_PASSWORD = os.environ.get('APP_PASSWORD')

    @classmethod
    def validate_auth_config(cls):
        """Validate authentication configuration at startup."""
        if not cls.APP_PASSWORD:
            raise ValueError(
                "APP_PASSWORD environment variable is required. "
                "Set it to enable authentication."
            )

    @classmethod
    def ensure_directories(cls):
        """Ensure all required directories exist."""
        cls.ISO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cls.PROFILES_DIR.mkdir(parents=True, exist_ok=True)
        cls.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        cls.WORK_DIR.mkdir(parents=True, exist_ok=True)
