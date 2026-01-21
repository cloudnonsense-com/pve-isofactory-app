from flask import Blueprint, render_template, request, jsonify, send_file, abort, session, redirect, url_for
from functools import wraps
from pathlib import Path
import threading

from app.config import Config
from app.iso_builder import build_custom_iso, build_lock
from app.profile_manager import ProfileManager

bp = Blueprint('main', __name__)


def login_required(f):
    """Decorator to require login for routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('authenticated'):
            # For API requests, return 401 JSON
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': 'Authentication required'}), 401
            # For browser requests, redirect to login
            return redirect(url_for('main.login'))
        return f(*args, **kwargs)
    return decorated_function


@bp.route('/login', methods=['GET', 'POST'])
def login():
    """Handle user login."""
    error = None

    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')

        if username == Config.APP_USERNAME and password == Config.APP_PASSWORD:
            session['authenticated'] = True
            return redirect(url_for('main.dashboard'))
        else:
            error = 'Invalid username or password'

    return render_template('login.html', error=error)


@bp.route('/logout')
def logout():
    """Handle user logout."""
    session.clear()
    return redirect(url_for('main.login'))


@bp.route('/')
@login_required
def dashboard():
    """Show the dashboard with list of saved profiles."""
    profiles = ProfileManager.list_profiles()
    return render_template('dashboard.html', profiles=profiles)


@bp.route('/profile/new')
@login_required
def new_profile():
    """Show form to create a new profile."""
    # Load default TOML template
    default_toml = ""
    try:
        if Config.DEFAULT_TOML_PATH.exists():
            default_toml = Config.DEFAULT_TOML_PATH.read_text()
    except Exception as e:
        print(f"Error loading default TOML: {e}")

    return render_template('profile_form.html',
                           profile=None,
                           default_toml=default_toml,
                           edit_mode=False)


@bp.route('/profile/<name>')
@login_required
def edit_profile(name):
    """Show form to edit an existing profile."""
    profile = ProfileManager.get_profile(name)
    if not profile:
        abort(404, description=f"Profile '{name}' not found")

    return render_template('profile_form.html',
                           profile=profile,
                           default_toml='',
                           edit_mode=True)


# Legacy route - redirect to dashboard
@bp.route('/index')
@login_required
def index():
    """Legacy route - redirect to dashboard."""
    return redirect(url_for('main.dashboard'))


@bp.route('/build', methods=['POST'])
@login_required
def build():
    """
    Build custom ISO from user-provided URL and TOML.

    Expects JSON payload:
    {
        "iso_url": "https://example.com/proxmox-ve_8.4-1.iso",
        "toml_content": "...",
        "netbird_config": {  // Optional
            "setup_key": "...",
            "use_dhcp": true,
            "static_ip": "...",  // Required if use_dhcp=false
            "gateway": "...",  // Required if use_dhcp=false
            ... // other optional fields
        }
    }

    Returns JSON with build status or error.
    """
    # Check if build is already in progress
    if build_lock.is_locked():
        current = build_lock.get_status()
        return jsonify({
            'success': False,
            'error': f"Build already in progress (started at {current['started_at']})",
            'current_build': current
        }), 409

    # Get request data
    data = request.get_json()
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400

    iso_url = data.get('iso_url', '').strip()
    toml_content = data.get('toml_content', '').strip()
    netbird_config = data.get('netbird_config')  # Optional

    # Validate inputs
    if not iso_url:
        return jsonify({
            'success': False,
            'error': 'ISO URL is required'
        }), 400

    if not toml_content:
        return jsonify({
            'success': False,
            'error': 'TOML content is required'
        }), 400

    # Shared result container (using list so it can be modified in closure)
    result_container = [None]

    # Start build in background thread
    def build_thread():
        try:
            result = build_custom_iso(iso_url, toml_content, netbird_config)
            print(f"Build completed")
            result_container[0] = result
        except Exception as e:
            import traceback
            error_msg = str(e)
            print(f"Build error in thread: {error_msg}")
            print(traceback.format_exc())
            result_container[0] = {
                'success': False,
                'error': error_msg
            }

    thread = threading.Thread(target=build_thread)
    thread.start()

    # Wait for build to complete (synchronous)
    thread.join()

    result = result_container[0] or {'success': False, 'error': 'Thread did not set result'}
    print(f"Final result: success={result.get('success')}")

    if result['success']:
        return jsonify(result), 200
    else:
        return jsonify(result), 500


@bp.route('/download/<iso_filename>')
@login_required
def download_iso(iso_filename):
    """
    Download a built ISO file.

    Security: Only allow downloading files from OUTPUT_DIR with .iso extension.
    """
    # Validate filename (prevent path traversal)
    if not iso_filename.endswith('.iso') or '/' in iso_filename or '\\' in iso_filename:
        abort(400, description="Invalid ISO filename")

    iso_path = Config.OUTPUT_DIR / iso_filename

    if not iso_path.exists():
        abort(404, description=f"ISO file '{iso_filename}' not found")

    try:
        return send_file(
            iso_path,
            as_attachment=True,
            download_name=iso_filename,
            mimetype='application/x-iso9660-image'
        )
    except Exception as e:
        abort(500, description=f"Error downloading ISO: {str(e)}")


@bp.route('/status')
@login_required
def build_status():
    """Get current build status."""
    status = build_lock.get_status()

    if status:
        return jsonify({
            'building': True,
            'current_build': status
        })
    else:
        return jsonify({
            'building': False
        })


@bp.route('/health')
def health():
    """Health check endpoint."""
    return jsonify({'status': 'ok'})


# ============================================================================
# Profile API Routes
# ============================================================================

@bp.route('/api/profiles', methods=['GET'])
@login_required
def api_list_profiles():
    """List all profiles."""
    profiles = ProfileManager.list_profiles()
    return jsonify({'success': True, 'profiles': profiles})


@bp.route('/api/profiles', methods=['POST'])
@login_required
def api_create_profile():
    """Create a new profile."""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': 'No JSON data provided'}), 400

    result = ProfileManager.save_profile(data, update_existing=False)

    if result['success']:
        return jsonify(result), 201
    else:
        return jsonify(result), 400


@bp.route('/api/profiles/<name>', methods=['GET'])
@login_required
def api_get_profile(name):
    """Get a single profile by name."""
    profile = ProfileManager.get_profile(name)
    if not profile:
        return jsonify({'success': False, 'error': f'Profile "{name}" not found'}), 404

    return jsonify({'success': True, 'profile': profile})


@bp.route('/api/profiles/<name>', methods=['PUT'])
@login_required
def api_update_profile(name):
    """Update an existing profile (handles rename)."""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': 'No JSON data provided'}), 400

    # Check if profile exists
    existing = ProfileManager.get_profile(name)
    if not existing:
        return jsonify({'success': False, 'error': f'Profile "{name}" not found'}), 404

    new_name = data.get('name', '').strip()

    # Handle rename if name changed
    if new_name and new_name != name:
        # First rename the profile
        rename_result = ProfileManager.rename_profile(name, new_name)
        if not rename_result['success']:
            return jsonify(rename_result), 400
        # Update the name for subsequent save
        name = new_name

    # Save updated data
    result = ProfileManager.save_profile(data, update_existing=True)

    if result['success']:
        return jsonify(result), 200
    else:
        return jsonify(result), 400


@bp.route('/api/profiles/<name>', methods=['DELETE'])
@login_required
def api_delete_profile(name):
    """Delete a profile."""
    if ProfileManager.delete_profile(name):
        return jsonify({'success': True, 'message': f'Profile "{name}" deleted'})
    else:
        return jsonify({'success': False, 'error': f'Profile "{name}" not found'}), 404


@bp.route('/api/profiles/<name>/build', methods=['POST'])
@login_required
def api_build_from_profile(name):
    """Build an ISO from a saved profile."""
    # Get profile data
    profile = ProfileManager.get_profile(name)
    if not profile:
        return jsonify({'success': False, 'error': f'Profile "{name}" not found'}), 404

    # Check if build is already in progress
    if build_lock.is_locked():
        current = build_lock.get_status()
        return jsonify({
            'success': False,
            'error': f"Build already in progress (started at {current['started_at']})",
            'current_build': current
        }), 409

    # Extract build parameters from profile
    iso_url = profile.get('iso_url', '').strip()
    toml_content = profile.get('toml_content', '').strip()
    netbird_config = profile.get('netbird_config')

    if not iso_url:
        return jsonify({'success': False, 'error': 'Profile missing ISO URL'}), 400

    if not toml_content:
        return jsonify({'success': False, 'error': 'Profile missing TOML content'}), 400

    # Shared result container
    result_container = [None]

    def build_thread():
        try:
            result = build_custom_iso(iso_url, toml_content, netbird_config, profile_name=name)
            print(f"Profile build completed for {name}")
            result_container[0] = result
        except Exception as e:
            import traceback
            error_msg = str(e)
            print(f"Profile build error for {name}: {error_msg}")
            print(traceback.format_exc())
            result_container[0] = {
                'success': False,
                'error': error_msg
            }

    thread = threading.Thread(target=build_thread)
    thread.start()
    thread.join()

    result = result_container[0] or {'success': False, 'error': 'Thread did not set result'}

    if result['success']:
        # Update last_built_at timestamp
        ProfileManager.update_last_built(name)
        return jsonify(result), 200
    else:
        return jsonify(result), 500
