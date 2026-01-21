# Use Python 3.11 on Debian for compatibility with Proxmox tools
FROM python:3.11-slim-bookworm

# Install system dependencies and Proxmox repository
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        gnupg \
        lsb-release \
        bash \
        xorriso \
        isolinux \
        syslinux-common && \
    # Add Proxmox repository
    echo "deb http://download.proxmox.com/debian/pve bookworm pve-no-subscription" > /etc/apt/sources.list.d/pve-install-repo.list && \
    # Add Proxmox GPG key
    curl -fsSL https://enterprise.proxmox.com/debian/proxmox-release-bookworm.gpg -o /etc/apt/trusted.gpg.d/proxmox-release-bookworm.gpg && \
    # Update and install proxmox-auto-install-assistant
    apt-get update && \
    apt-get install -y --no-install-recommends proxmox-auto-install-assistant && \
    # Clean up
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Set up working directory
WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ /app/app/
COPY scripts/ /app/scripts/
COPY default_answer.toml /app/default_answer.toml

# Create necessary directories
RUN mkdir -p /app/cache/isos /app/output /tmp/pve-build

# Set environment variables
ENV FLASK_APP=app \
    PYTHONUNBUFFERED=1

# Expose Flask port
EXPOSE 5000

# Run Flask application
CMD ["python", "-m", "flask", "run", "--host=0.0.0.0"]
