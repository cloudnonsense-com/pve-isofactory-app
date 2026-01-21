"""Profile management for saving and loading ISO build configurations."""
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import yaml

from app.config import Config


class ProfileManager:
    """Manages profile CRUD operations for ISO build configurations."""

    @staticmethod
    def _sanitize_name(name: str) -> str:
        """Convert profile name to safe filename.

        - Lowercase
        - Replace spaces and special characters with hyphens
        - Remove consecutive hyphens
        - Strip leading/trailing hyphens
        """
        sanitized = name.lower()
        sanitized = re.sub(r'[^a-z0-9]+', '-', sanitized)
        sanitized = re.sub(r'-+', '-', sanitized)
        sanitized = sanitized.strip('-')
        return sanitized or 'unnamed'

    @staticmethod
    def _get_profile_path(name: str) -> Path:
        """Get the file path for a profile by sanitized name."""
        sanitized = ProfileManager._sanitize_name(name)
        return Config.PROFILES_DIR / f"{sanitized}.yml"

    @classmethod
    def list_profiles(cls) -> List[Dict]:
        """List all profiles with summary information.

        Returns list of dicts sorted by updated_at (most recent first).
        """
        profiles = []

        for profile_path in Config.PROFILES_DIR.glob('*.yml'):
            try:
                with open(profile_path, 'r') as f:
                    data = yaml.safe_load(f)
                    if data:
                        profiles.append({
                            'name': data.get('name', profile_path.stem),
                            'filename': profile_path.name,
                            'iso_url': data.get('iso_url', ''),
                            'has_netbird': bool(data.get('netbird_config')),
                            'created_at': data.get('created_at'),
                            'updated_at': data.get('updated_at'),
                            'last_built_at': data.get('last_built_at')
                        })
            except Exception as e:
                print(f"Error loading profile {profile_path}: {e}")
                continue

        # Sort by updated_at descending (most recent first)
        profiles.sort(
            key=lambda p: p.get('updated_at') or '',
            reverse=True
        )

        return profiles

    @classmethod
    def get_profile(cls, name: str) -> Optional[Dict]:
        """Load a single profile by name.

        Args:
            name: Profile name (will be sanitized to find file)

        Returns:
            Profile data dict or None if not found
        """
        profile_path = cls._get_profile_path(name)

        if not profile_path.exists():
            return None

        try:
            with open(profile_path, 'r') as f:
                return yaml.safe_load(f)
        except Exception as e:
            print(f"Error loading profile {name}: {e}")
            return None

    @classmethod
    def save_profile(cls, data: Dict, update_existing: bool = False) -> Dict:
        """Save a profile to disk.

        Args:
            data: Profile data including 'name', 'iso_url', 'toml_content', etc.
            update_existing: If True, update timestamps for existing profile

        Returns:
            Dict with 'success', 'name', 'filename', and optional 'error'
        """
        name = data.get('name', '').strip()
        if not name:
            return {'success': False, 'error': 'Profile name is required'}

        iso_url = data.get('iso_url', '').strip()
        if not iso_url:
            return {'success': False, 'error': 'ISO URL is required'}

        toml_content = data.get('toml_content', '').strip()
        if not toml_content:
            return {'success': False, 'error': 'TOML content is required'}

        profile_path = cls._get_profile_path(name)
        now = datetime.utcnow().isoformat()

        # Build profile data
        profile_data = {
            'name': name,
            'iso_url': iso_url,
            'toml_content': toml_content,
            'updated_at': now
        }

        # Handle optional netbird config
        netbird_config = data.get('netbird_config')
        if netbird_config:
            profile_data['netbird_config'] = netbird_config

        # Set created_at for new profiles, preserve for existing
        if update_existing and profile_path.exists():
            try:
                with open(profile_path, 'r') as f:
                    existing = yaml.safe_load(f) or {}
                    profile_data['created_at'] = existing.get('created_at', now)
                    # Preserve last_built_at if exists
                    if existing.get('last_built_at'):
                        profile_data['last_built_at'] = existing['last_built_at']
            except Exception:
                profile_data['created_at'] = now
        else:
            if profile_path.exists() and not update_existing:
                return {
                    'success': False,
                    'error': f'Profile "{name}" already exists'
                }
            profile_data['created_at'] = now

        try:
            with open(profile_path, 'w') as f:
                yaml.dump(profile_data, f, default_flow_style=False, allow_unicode=True)

            return {
                'success': True,
                'name': name,
                'filename': profile_path.name
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}

    @classmethod
    def delete_profile(cls, name: str) -> bool:
        """Delete a profile by name.

        Args:
            name: Profile name (will be sanitized to find file)

        Returns:
            True if deleted, False if not found
        """
        profile_path = cls._get_profile_path(name)

        if not profile_path.exists():
            return False

        try:
            profile_path.unlink()
            return True
        except Exception as e:
            print(f"Error deleting profile {name}: {e}")
            return False

    @classmethod
    def update_last_built(cls, name: str) -> None:
        """Update the last_built_at timestamp for a profile.

        Called after a successful build.

        Args:
            name: Profile name
        """
        profile_path = cls._get_profile_path(name)

        if not profile_path.exists():
            return

        try:
            with open(profile_path, 'r') as f:
                data = yaml.safe_load(f) or {}

            data['last_built_at'] = datetime.utcnow().isoformat()

            with open(profile_path, 'w') as f:
                yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
        except Exception as e:
            print(f"Error updating last_built_at for {name}: {e}")

    @classmethod
    def rename_profile(cls, old_name: str, new_name: str) -> Dict:
        """Rename a profile (change its name and filename).

        Args:
            old_name: Current profile name
            new_name: New profile name

        Returns:
            Dict with 'success', 'name', 'filename', and optional 'error'
        """
        old_path = cls._get_profile_path(old_name)
        new_path = cls._get_profile_path(new_name)

        if not old_path.exists():
            return {'success': False, 'error': f'Profile "{old_name}" not found'}

        if old_path != new_path and new_path.exists():
            return {'success': False, 'error': f'Profile "{new_name}" already exists'}

        try:
            # Load existing data
            with open(old_path, 'r') as f:
                data = yaml.safe_load(f) or {}

            # Update name and timestamp
            data['name'] = new_name
            data['updated_at'] = datetime.utcnow().isoformat()

            # Write to new path
            with open(new_path, 'w') as f:
                yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

            # Remove old file if different
            if old_path != new_path:
                old_path.unlink()

            return {
                'success': True,
                'name': new_name,
                'filename': new_path.name
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}
