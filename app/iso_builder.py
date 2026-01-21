import os
import shutil
import subprocess
import threading
import requests
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime
import hashlib
from jinja2 import Template

from app.config import Config


class BuildLock:
    """Thread-safe lock for ensuring only one build at a time."""

    def __init__(self):
        self._lock = threading.Lock()
        self._current_build: Optional[Dict[str, Any]] = None

    def acquire(self, build_id: str) -> bool:
        """
        Try to acquire the build lock.

        Returns:
            True if lock acquired, False if build already in progress
        """
        if self._lock.acquire(blocking=False):
            self._current_build = {
                'build_id': build_id,
                'started_at': datetime.utcnow().isoformat(),
                'status': 'running'
            }
            return True
        return False

    def release(self):
        """Release the build lock."""
        self._current_build = None
        self._lock.release()

    def get_status(self) -> Optional[Dict[str, Any]]:
        """Get current build status."""
        return self._current_build

    def is_locked(self) -> bool:
        """Check if a build is currently in progress."""
        return self._current_build is not None


# Global build lock instance
build_lock = BuildLock()


class ISOBuilder:
    """Build custom Proxmox ISOs with auto-install configuration."""

    def __init__(self, iso_url: str, toml_content: str, netbird_config: Optional[Dict[str, Any]] = None, profile_name: Optional[str] = None):
        """
        Initialize ISO builder.

        Args:
            iso_url: URL to download the Proxmox ISO from
            toml_content: TOML answer file content
            netbird_config: Optional Netbird LXC deployment configuration
            profile_name: Optional profile name for output filename
        """
        self.iso_url = iso_url
        self.toml_content = toml_content
        self.netbird_config = netbird_config
        self.profile_name = profile_name or "custom"
        self.build_id = self._generate_build_id()

    def _generate_build_id(self) -> str:
        """Generate a unique build ID based on timestamp."""
        return datetime.utcnow().strftime('%Y%m%d_%H%M%S')

    def _get_iso_filename_from_url(self) -> str:
        """Extract ISO filename from URL."""
        return self.iso_url.rstrip('/').split('/')[-1]

    def _get_iso_prefix_from_url(self) -> str:
        """Extract ISO prefix from URL (filename without .iso extension)."""
        filename = self._get_iso_filename_from_url()
        if filename.lower().endswith('.iso'):
            return filename[:-4]
        return filename

    def download_source_iso(self) -> Path:
        """
        Download source ISO from provided URL.

        Returns:
            Path to the downloaded ISO file
        """
        iso_filename = self._get_iso_filename_from_url()
        iso_path = Config.ISO_CACHE_DIR / iso_filename

        # Check if already cached
        if iso_path.exists():
            print(f"Using cached ISO: {iso_path}")
            return iso_path

        print(f"Downloading ISO from {self.iso_url}...")

        try:
            response = requests.get(self.iso_url, stream=True, timeout=300)
            response.raise_for_status()

            # Download with progress
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0

            with open(iso_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size > 0:
                            percent = (downloaded / total_size) * 100
                            print(f"Downloaded: {percent:.1f}%", end='\r')

            print(f"\nISO downloaded successfully: {iso_path}")
            return iso_path

        except Exception as e:
            if iso_path.exists():
                iso_path.unlink()
            raise RuntimeError(f"Failed to download ISO from {self.iso_url}: {e}")

    def _prepare_netbird_script(self, work_dir: Path) -> Path:
        """
        Prepare the Netbird deployment script using Jinja2 template.

        Args:
            work_dir: Working directory for the build

        Returns:
            Path to the rendered script file

        Raises:
            RuntimeError: If config is invalid or template not found
        """
        if not self.netbird_config:
            raise RuntimeError("Netbird config is required but not provided")

        # Validate required fields
        setup_key = self.netbird_config.get('setup_key', '').strip()
        if not setup_key:
            raise RuntimeError("Netbird setup_key is required but was empty or missing")

        # Load Jinja2 template
        template_path = Path(__file__).parent.parent / "scripts" / "deploy-netbird-lxc.sh.j2"
        if not template_path.exists():
            raise RuntimeError(f"Netbird template not found at {template_path}")

        template_content = template_path.read_text()
        template = Template(template_content)

        # Prepare template context with all variables and defaults
        context = {
            'netbird_key': setup_key,
            'use_dhcp': self.netbird_config.get('use_dhcp', True),
            'static_ip': self.netbird_config.get('static_ip', ''),
            'gateway': self.netbird_config.get('gateway', ''),
            'dns': self.netbird_config.get('dns', '8.8.8.8'),
            'bridge': self.netbird_config.get('bridge', 'vmbr0'),
            'container_id': self.netbird_config.get('container_id', ''),
            'hostname': self.netbird_config.get('hostname', ''),
            'memory': self.netbird_config.get('memory', 512),
            'cores': self.netbird_config.get('cores', 1),
            'disk_size': self.netbird_config.get('disk_size', 8),
            'storage': self.netbird_config.get('storage', 'local-lvm'),
        }

        # Render the template
        print(f"Rendering Netbird script with Jinja2 template...")
        rendered_script = template.render(**context)

        # Write the rendered script
        script_path = work_dir / "netbird-deploy.sh"
        script_path.write_text(rendered_script)

        # Make it executable
        os.chmod(script_path, 0o755)

        print(f"Netbird deployment script prepared: {script_path}")
        return script_path

    def build_iso(self) -> Path:
        """
        Build the custom ISO with auto-install configuration.

        Returns:
            Path to the built ISO file

        Raises:
            RuntimeError: If build fails
        """
        # Create work directory
        work_dir = Config.WORK_DIR / self.build_id
        if work_dir.exists():
            shutil.rmtree(work_dir)
        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            # 1. Download source ISO
            source_iso = self.download_source_iso()

            # 2. Prepare Netbird script if configured
            netbird_script_path = None
            toml_content = self.toml_content

            if self.netbird_config:
                print("Preparing Netbird deployment script...")
                netbird_script_path = self._prepare_netbird_script(work_dir)

                # Inject [first-boot] section into TOML
                print("Injecting [first-boot] section into TOML answer file...")
                first_boot_section = """

[first-boot]
source = "from-iso"
ordering = "fully-up"
"""
                toml_content = toml_content.rstrip() + first_boot_section

            # 3. Write TOML answer file
            print("Writing TOML answer file...")
            answer_file = work_dir / "answer.toml"
            answer_file.write_text(toml_content)
            print(f"Answer file created: {answer_file}")

            # 4. Build custom ISO using proxmox-auto-install-assistant
            iso_prefix = self._get_iso_prefix_from_url()
            output_iso = Config.OUTPUT_DIR / f"{iso_prefix}-{self.profile_name}-{self.build_id}.iso"

            print(f"Building custom ISO with proxmox-auto-install-assistant...")

            cmd = [
                'proxmox-auto-install-assistant',
                'prepare-iso',
                str(source_iso),
                '--fetch-from', 'iso',
                '--answer-file', str(answer_file),
                '--output', str(output_iso)
            ]

            # Add --on-first-boot flag if Netbird is configured
            if netbird_script_path:
                cmd.extend(['--on-first-boot', str(netbird_script_path)])
                print(f"Including Netbird deployment script: {netbird_script_path}")

            print(f"Running: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600  # 10 minute timeout
            )

            if result.returncode != 0:
                raise RuntimeError(
                    f"ISO build failed:\nSTDOUT: {result.stdout}\nSTDERR: {result.stderr}"
                )

            print(f"ISO built successfully: {output_iso}")
            return output_iso

        finally:
            # Cleanup work directory
            if work_dir.exists():
                shutil.rmtree(work_dir)


def build_custom_iso(iso_url: str, toml_content: str, netbird_config: Optional[Dict[str, Any]] = None, profile_name: Optional[str] = None) -> Dict[str, Any]:
    """
    Build a custom ISO (main entry point for Flask routes).

    Args:
        iso_url: URL to download the Proxmox ISO from
        toml_content: TOML answer file content
        netbird_config: Optional Netbird LXC deployment configuration
        profile_name: Optional profile name for output filename

    Returns:
        Dictionary with build result information

    Raises:
        RuntimeError: If build fails or lock cannot be acquired
    """
    build_id = datetime.utcnow().strftime('%Y%m%d_%H%M%S')

    # Try to acquire lock
    if not build_lock.acquire(build_id):
        current = build_lock.get_status()
        raise RuntimeError(
            f"Build already in progress (started at {current['started_at']}). "
            f"Please wait for the current build to complete."
        )

    try:
        builder = ISOBuilder(iso_url, toml_content, netbird_config, profile_name)
        output_iso = builder.build_iso()

        return {
            'success': True,
            'build_id': build_id,
            'iso_filename': output_iso.name,
            'iso_path': str(output_iso),
            'iso_size_mb': round(output_iso.stat().st_size / (1024 * 1024), 2),
            'completed_at': datetime.utcnow().isoformat()
        }

    except Exception as e:
        import traceback
        error_msg = str(e)
        print(f"Build error: {error_msg}")
        print(traceback.format_exc())
        return {
            'success': False,
            'build_id': build_id,
            'error': error_msg,
            'completed_at': datetime.utcnow().isoformat()
        }

    finally:
        build_lock.release()
