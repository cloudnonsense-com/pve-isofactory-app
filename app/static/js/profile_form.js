// Profile form functionality

// Toggle Netbird configuration section
document.getElementById('enable_netbird').addEventListener('change', function(e) {
    const netbirdConfig = document.getElementById('netbird_config');
    if (e.target.checked) {
        netbirdConfig.classList.remove('hidden');
    } else {
        netbirdConfig.classList.add('hidden');
    }
});

// Toggle static IP fields
document.getElementById('use_dhcp').addEventListener('change', function(e) {
    const staticIpFields = document.getElementById('static_ip_fields');
    if (e.target.checked) {
        staticIpFields.classList.add('hidden');
    } else {
        staticIpFields.classList.remove('hidden');
    }
});

/**
 * Collect all form data into a profile object
 */
function collectFormData() {
    const data = {
        name: document.getElementById('profile_name').value.trim(),
        iso_url: document.getElementById('iso_url').value.trim(),
        toml_content: document.getElementById('toml_content').value.trim()
    };

    // Collect Netbird configuration if enabled
    const enableNetbird = document.getElementById('enable_netbird').checked;

    if (enableNetbird) {
        const useDhcp = document.getElementById('use_dhcp').checked;

        data.netbird_config = {
            setup_key: document.getElementById('netbird_key').value.trim(),
            use_dhcp: useDhcp
        };

        // Add static IP config if not using DHCP
        if (!useDhcp) {
            data.netbird_config.static_ip = document.getElementById('static_ip').value.trim();
            data.netbird_config.gateway = document.getElementById('gateway').value.trim();
        }

        // Add optional advanced fields
        const containerId = document.getElementById('container_id').value.trim();
        const hostname = document.getElementById('hostname').value.trim();
        const dns = document.getElementById('dns').value.trim();
        const bridge = document.getElementById('bridge').value.trim();
        const memory = document.getElementById('memory').value.trim();
        const cores = document.getElementById('cores').value.trim();
        const diskSize = document.getElementById('disk_size').value.trim();
        const storage = document.getElementById('storage').value.trim();

        if (containerId) data.netbird_config.container_id = containerId;
        if (hostname) data.netbird_config.hostname = hostname;
        if (dns) data.netbird_config.dns = dns;
        if (bridge) data.netbird_config.bridge = bridge;
        if (memory) data.netbird_config.memory = parseInt(memory, 10);
        if (cores) data.netbird_config.cores = parseInt(cores, 10);
        if (diskSize) data.netbird_config.disk_size = parseInt(diskSize, 10);
        if (storage) data.netbird_config.storage = storage;
    }

    return data;
}

/**
 * Validate the form
 */
function validateForm() {
    const name = document.getElementById('profile_name').value.trim();
    const isoUrl = document.getElementById('iso_url').value.trim();
    const tomlContent = document.getElementById('toml_content').value.trim();

    if (!name) {
        alert('Profile name is required');
        return false;
    }

    if (!isoUrl) {
        alert('ISO URL is required');
        return false;
    }

    if (!tomlContent) {
        alert('TOML content is required');
        return false;
    }

    // Validate Netbird config if enabled
    const enableNetbird = document.getElementById('enable_netbird').checked;
    if (enableNetbird) {
        const netbirdKey = document.getElementById('netbird_key').value.trim();
        const useDhcp = document.getElementById('use_dhcp').checked;
        const staticIp = document.getElementById('static_ip').value.trim();
        const gateway = document.getElementById('gateway').value.trim();

        if (!netbirdKey) {
            alert('Netbird Setup Key is required when Netbird is enabled');
            return false;
        }

        if (!useDhcp) {
            if (!staticIp) {
                alert('Static IP/CIDR is required when DHCP is disabled');
                return false;
            }
            if (!gateway) {
                alert('Gateway IP is required when DHCP is disabled');
                return false;
            }
        }
    }

    return true;
}

/**
 * Save the profile (without building)
 */
function saveProfile() {
    if (!validateForm()) return;

    const statusDiv = document.getElementById('status');
    const resultDiv = document.getElementById('result');
    const saveButton = document.getElementById('saveButton');
    const buildButton = document.getElementById('buildButton');
    const deleteButton = document.getElementById('deleteButton');

    const data = collectFormData();
    const editMode = document.getElementById('edit_mode').value === 'true';
    const originalName = document.getElementById('original_name').value;

    // Disable buttons
    saveButton.disabled = true;
    buildButton.disabled = true;
    deleteButton.disabled = true;
    statusDiv.innerHTML = '<p>Saving profile...</p>';
    resultDiv.innerHTML = '';

    // Determine API endpoint and method
    let url, method;
    if (editMode) {
        url = `/api/profiles/${encodeURIComponent(originalName)}`;
        method = 'PUT';
    } else {
        url = '/api/profiles';
        method = 'POST';
    }

    fetch(url, {
        method: method,
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(data)
    })
    .then(response => {
        if (response.status === 401) {
            window.location.href = '/login';
            return null;
        }
        return response.json();
    })
    .then(data => {
        if (!data) return;

        statusDiv.innerHTML = '';
        saveButton.disabled = false;
        buildButton.disabled = false;
        deleteButton.disabled = false;

        if (data.success) {
            resultDiv.innerHTML =
                '<div class="build-result build-success">' +
                '<h3>Profile Saved</h3>' +
                '<p>Profile "' + data.name + '" has been saved successfully.</p>' +
                '</div>';

            // Update hidden fields for subsequent saves
            document.getElementById('edit_mode').value = 'true';
            document.getElementById('original_name').value = data.name;

            // Show delete button now that we're in edit mode
            deleteButton.style.display = '';
        } else {
            resultDiv.innerHTML =
                '<div class="build-result build-error">' +
                '<h3>Save Failed</h3>' +
                '<p>' + data.error + '</p>' +
                '</div>';
        }
    })
    .catch(error => {
        statusDiv.innerHTML = '';
        saveButton.disabled = false;
        buildButton.disabled = false;
        deleteButton.disabled = false;
        resultDiv.innerHTML =
            '<div class="build-result build-error">' +
            '<h3>Error</h3>' +
            '<p>' + error.message + '</p>' +
            '</div>';
    });
}

/**
 * Build the profile (save first, then build)
 */
function buildProfile() {
    if (!validateForm()) return;

    const statusDiv = document.getElementById('status');
    const resultDiv = document.getElementById('result');
    const saveButton = document.getElementById('saveButton');
    const buildButton = document.getElementById('buildButton');
    const deleteButton = document.getElementById('deleteButton');

    const data = collectFormData();
    const editMode = document.getElementById('edit_mode').value === 'true';
    const originalName = document.getElementById('original_name').value;

    // Disable all buttons during operation
    saveButton.disabled = true;
    buildButton.disabled = true;
    deleteButton.disabled = true;
    statusDiv.innerHTML = '<p>Saving profile...</p>';
    resultDiv.innerHTML = '';

    // Determine save endpoint
    let saveUrl, saveMethod;
    if (editMode) {
        saveUrl = `/api/profiles/${encodeURIComponent(originalName)}`;
        saveMethod = 'PUT';
    } else {
        saveUrl = '/api/profiles';
        saveMethod = 'POST';
    }

    // First save the profile
    fetch(saveUrl, {
        method: saveMethod,
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(response => {
        if (response.status === 401) {
            window.location.href = '/login';
            return null;
        }
        return response.json();
    })
    .then(saveResult => {
        if (!saveResult) return null;
        if (!saveResult.success) {
            throw new Error(saveResult.error);
        }

        // Update hidden fields for edit mode
        document.getElementById('edit_mode').value = 'true';
        document.getElementById('original_name').value = saveResult.name;
        document.getElementById('profile_name').value = saveResult.name;

        // Show delete button now that we're in edit mode
        deleteButton.style.display = '';

        // Show build status
        statusDiv.innerHTML = '<div class="build-status-banner"><div class="spinner"></div><span>Building ISO... This may take several minutes.</span></div>';

        // Now build the ISO
        return fetch(`/api/profiles/${encodeURIComponent(saveResult.name)}/build`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'}
        });
    })
    .then(response => {
        if (!response) return null;
        if (response.status === 401) {
            window.location.href = '/login';
            return null;
        }
        return response.json();
    })
    .then(buildResult => {
        if (!buildResult) return;

        statusDiv.innerHTML = '';
        saveButton.disabled = false;
        buildButton.disabled = false;
        deleteButton.disabled = false;

        if (buildResult.success) {
            resultDiv.innerHTML =
                '<div class="build-result build-success">' +
                '<h3>Build Successful</h3>' +
                '<p>ISO Filename: ' + buildResult.iso_filename + '</p>' +
                '<p>Size: ' + buildResult.iso_size_mb + ' MB</p>' +
                '<p><a href="/download/' + buildResult.iso_filename + '" class="btn btn-primary">Download ISO</a></p>' +
                '</div>';
        } else {
            resultDiv.innerHTML =
                '<div class="build-result build-error">' +
                '<h3>Build Failed</h3>' +
                '<p>' + buildResult.error + '</p>' +
                '<p>Profile was saved successfully.</p>' +
                '</div>';
        }
    })
    .catch(error => {
        statusDiv.innerHTML = '';
        saveButton.disabled = false;
        buildButton.disabled = false;
        deleteButton.disabled = false;
        resultDiv.innerHTML =
            '<div class="build-result build-error">' +
            '<h3>Error</h3>' +
            '<p>' + error.message + '</p>' +
            '</div>';
    });
}

/**
 * Show delete confirmation modal
 */
function confirmDelete() {
    const profileName = document.getElementById('profile_name').value.trim();
    document.getElementById('delete-profile-name').textContent = profileName;
    document.getElementById('delete-modal').classList.remove('hidden');
}

/**
 * Close delete confirmation modal
 */
function closeDeleteModal() {
    document.getElementById('delete-modal').classList.add('hidden');
}

/**
 * Delete the profile
 */
function deleteProfile() {
    const originalName = document.getElementById('original_name').value;
    const displayName = document.getElementById('profile_name').value.trim();
    const name = originalName || displayName;

    fetch(`/api/profiles/${encodeURIComponent(name)}`, {
        method: 'DELETE'
    })
    .then(response => {
        if (response.status === 401) {
            window.location.href = '/login';
            return null;
        }
        return response.json();
    })
    .then(data => {
        if (!data) return;
        closeDeleteModal();

        if (data.success) {
            // Redirect to dashboard after successful delete
            window.location.href = '/';
        } else {
            alert('Failed to delete profile: ' + data.error);
        }
    })
    .catch(error => {
        closeDeleteModal();
        alert('Error deleting profile: ' + error.message);
    });
}

// Modal event listeners
document.addEventListener('click', function(e) {
    const modal = document.getElementById('delete-modal');
    if (e.target === modal) {
        closeDeleteModal();
    }
});

document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
        const modal = document.getElementById('delete-modal');
        if (!modal.classList.contains('hidden')) {
            closeDeleteModal();
        }
    }
});
