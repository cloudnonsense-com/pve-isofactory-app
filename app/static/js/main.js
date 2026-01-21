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

// Form submission
document.getElementById('buildForm').addEventListener('submit', function(e) {
    e.preventDefault();

    const isoUrl = document.getElementById('iso_url').value;
    const tomlContent = document.getElementById('toml_content').value;
    const statusDiv = document.getElementById('status');
    const resultDiv = document.getElementById('result');
    const buildButton = document.getElementById('buildButton');

    // Collect Netbird configuration if enabled
    let netbirdConfig = null;
    const enableNetbird = document.getElementById('enable_netbird').checked;

    if (enableNetbird) {
        const netbirdKey = document.getElementById('netbird_key').value.trim();
        const useDhcp = document.getElementById('use_dhcp').checked;
        const staticIp = document.getElementById('static_ip').value.trim();
        const gateway = document.getElementById('gateway').value.trim();

        // Validation
        if (!netbirdKey) {
            alert('Netbird Setup Key is required when Netbird is enabled');
            return;
        }

        if (!useDhcp) {
            if (!staticIp) {
                alert('Static IP/CIDR is required when DHCP is disabled');
                return;
            }
            if (!gateway) {
                alert('Gateway IP is required when DHCP is disabled');
                return;
            }
        }

        // Build netbird config object
        netbirdConfig = {
            setup_key: netbirdKey,
            use_dhcp: useDhcp
        };

        // Add static IP config if not using DHCP
        if (!useDhcp) {
            netbirdConfig.static_ip = staticIp;
            netbirdConfig.gateway = gateway;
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

        if (containerId) netbirdConfig.container_id = containerId;
        if (hostname) netbirdConfig.hostname = hostname;
        if (dns) netbirdConfig.dns = dns;
        if (bridge) netbirdConfig.bridge = bridge;
        if (memory) netbirdConfig.memory = parseInt(memory, 10);
        if (cores) netbirdConfig.cores = parseInt(cores, 10);
        if (diskSize) netbirdConfig.disk_size = parseInt(diskSize, 10);
        if (storage) netbirdConfig.storage = storage;
    }

    // Clear previous results
    resultDiv.innerHTML = '';
    statusDiv.innerHTML = '<p>Building ISO... This may take several minutes.</p>';
    buildButton.disabled = true;

    // Build request payload
    const payload = {
        iso_url: isoUrl,
        toml_content: tomlContent
    };

    if (netbirdConfig) {
        payload.netbird_config = netbirdConfig;
    }

    // Send build request
    fetch('/build', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload)
    })
    .then(response => {
        // Handle 401 unauthorized - redirect to login
        if (response.status === 401) {
            window.location.href = '/login';
            return null;
        }
        return response.json();
    })
    .then(data => {
        if (!data) return; // Redirecting to login

        statusDiv.innerHTML = '';
        buildButton.disabled = false;

        if (data.success) {
            resultDiv.innerHTML =
                '<h2>Build Successful</h2>' +
                '<p>ISO Filename: ' + data.iso_filename + '</p>' +
                '<p>Size: ' + data.iso_size_mb + ' MB</p>' +
                '<p><a href="/download/' + data.iso_filename + '">Download ISO</a></p>';
        } else {
            resultDiv.innerHTML =
                '<h2>Build Failed</h2>' +
                '<p>Error: ' + data.error + '</p>';
        }
    })
    .catch(error => {
        statusDiv.innerHTML = '';
        buildButton.disabled = false;
        resultDiv.innerHTML =
            '<h2>Error</h2>' +
            '<p>' + error.message + '</p>';
    });
});
