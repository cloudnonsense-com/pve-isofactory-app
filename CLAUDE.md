# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a web-based Proxmox VE - ISO Factory. It provides a Flask web interface for generating customized Proxmox VE installation ISOs with embedded auto-install answer files using the `proxmox-auto-install-assistant` tool.

## Architecture

### Core Components

1. **Flask Application (`app/`)**
   - `__init__.py`: Application factory pattern creating Flask app
   - `main.py`: Blueprint with all HTTP routes and request handling
   - `config.py`: Centralized configuration with directory paths
   - `iso_builder.py`: ISO building logic with thread-safe build locking

2. **ISO Building Pipeline**
   - Downloads source Proxmox ISO from user-provided URL (cached in `/app/cache/isos`)
   - Accepts TOML answer file configuration from web form
   - Optionally accepts Netbird LXC deployment configuration
   - Invokes `proxmox-auto-install-assistant prepare-iso` to embed answer file
   - If Netbird enabled: renders `scripts/deploy-netbird-lxc.sh.j2` template and includes via `--on-first-boot` flag
   - Outputs custom ISO to `/app/output` directory
   - Work directory `/tmp/pve-build` is used for temporary build artifacts

3. **Build Locking**
   - `BuildLock` class in `iso_builder.py` ensures only one ISO build at a time
   - Uses Python threading lock to prevent concurrent builds
   - Provides status tracking for current build

4. **Frontend Assets (`app/static/`)**
   - `static/css/styles.css`: Responsive styles with automatic dark mode (prefers-color-scheme)
   - `static/js/main.js`: Client-side form handling, async build requests, status updates, Netbird configuration
   - Modern UI with centered layout, CSS custom properties for theming
   - Real-time build status feedback with disabled button state during builds
   - Optional Netbird LXC deployment form with conditional fields (DHCP vs static IP)

5. **Netbird LXC Deployment (`scripts/`)**
   - `deploy-netbird-lxc.sh.j2`: Jinja2 template for first-boot Netbird LXC container deployment
   - Renders with user configuration (setup key, network, resources)
   - Executed on Proxmox first boot via `[first-boot]` section in answer file
   - Creates unprivileged Debian 12 LXC container with Netbird VPN pre-configured

### Request Flow

```
User submits form → POST /build → build_custom_iso() → ISOBuilder
→ download_source_iso() (cached if exists)
→ [if Netbird enabled] prepare_netbird_script() (render Jinja2 template)
→ [if Netbird enabled] inject [first-boot] section into TOML
→ write TOML answer file
→ run proxmox-auto-install-assistant (with --on-first-boot if Netbird enabled)
→ return download link → GET /download/<filename>
```

## Development Commands

### Running Locally (Development)
```bash
# Direct Python execution with debug mode
python run.py
```
This starts Flask in debug mode on `0.0.0.0:5000`.

### Running with Docker

```bash
# Build the container
docker-compose build

# Start the service
docker-compose up

# View logs
docker-compose logs -f pve-isofactory

# Stop the service
docker-compose down
```

The container runs on port 5000 and includes:
- Debian bookworm base with Python 3.11
- Proxmox repository and `proxmox-auto-install-assistant` tool
- `xorriso`, `isolinux`, and `syslinux-common` for ISO building

### Health Check
```bash
curl http://localhost:5000/health
```

## Key Files

- `default_answer.toml`: Template TOML answer file loaded into the web form by default
- `app/templates/index.html`: Main web interface template with Netbird configuration form
- `app/static/css/styles.css`: CSS with dark mode support, responsive design, and Netbird section styling
- `app/static/js/main.js`: Frontend JavaScript for form submission, build feedback, and Netbird form logic
- `scripts/deploy-netbird-lxc.sh.j2`: Jinja2 template for Netbird LXC deployment script
- `Dockerfile`: Multi-stage build installing Proxmox tools and Python dependencies
- `docker-compose.yml`: Service definition with resource limits (2 CPU, 4GB RAM)
- `requirements.txt`: Flask 3.0.0, Jinja2 3.1.4, requests, gunicorn

## API Endpoints

- `GET /`: Main web interface with form
- `POST /build`: Build custom ISO
  - Expects JSON: `{iso_url, toml_content, netbird_config?}`
  - `netbird_config` (optional): `{setup_key, use_dhcp, static_ip?, gateway?, dns?, bridge?, container_id?, hostname?, memory?, cores?, disk_size?, storage?}`
  - Returns: `{success, iso_filename, iso_size_mb}` or error
- `GET /download/<iso_filename>`: Download built ISO (path traversal protection)
- `GET /status`: Current build status
- `GET /health`: Health check endpoint

## Important Constraints

1. **Single Build Limitation**: Only one ISO build can run at a time due to `BuildLock`
2. **Build Timeout**: ISO builds have a 10-minute (600s) timeout
3. **Security**: Download endpoint validates filenames to prevent path traversal attacks
4. **Caching**: Source ISOs are cached by filename to avoid re-downloading
5. **Synchronous Builds**: Despite threading, builds are synchronous from the API perspective (thread.join())

## TOML Answer File Format

The answer file follows Proxmox auto-install format with sections:
- `[global]`: Keyboard, country, FQDN template, root credentials, SSH keys
- `[network]`: Network config (DHCP or static IP)
- `[disk-setup]`: Filesystem type, disk selection, LVM settings
- `[first-boot]`: (optional, auto-injected when Netbird enabled) Specifies first-boot script execution
  - `source = "from-iso"`: Script is embedded in the ISO
  - `ordering = "fully-up"`: Execute after network is fully configured

Placeholders in FQDN (e.g., `<org>`, `<site>`, `<###>`) are replaced during installation.

## Netbird LXC Deployment

When enabled via the web UI, ISO Factory will:

1. **Render Template**: Process `scripts/deploy-netbird-lxc.sh.j2` with user configuration
2. **Inject Script**: Include rendered script in ISO via `--on-first-boot` flag
3. **Add TOML Section**: Automatically add `[first-boot]` section to answer file
4. **First Boot Execution**: On Proxmox first boot, the script:
   - Downloads Debian 12 LXC template if missing
   - Creates unprivileged LXC container with specified resources
   - Configures networking (DHCP or static IP)
   - Installs and configures Netbird VPN client
   - Enables Netbird service to start on container boot

### Netbird Configuration Options

**Required:**
- `setup_key`: Netbird setup key for authentication

**Network (choose one):**
- DHCP mode (default): `use_dhcp: true`
- Static IP mode: `use_dhcp: false`, `static_ip: "192.168.1.100/24"`, `gateway: "192.168.1.1"`

**Optional (with defaults):**
- `container_id`: LXC container ID (auto-generated if empty)
- `hostname`: Container hostname (defaults to `netbird-{CTID}`)
- `dns`: DNS server (default: `8.8.8.8`)
- `bridge`: Network bridge (default: `vmbr0`)
- `memory`: RAM in MB (default: `512`)
- `cores`: CPU cores (default: `1`)
- `disk_size`: Disk size in GB (default: `8`)
- `storage`: Storage location (default: `local-lvm`)
