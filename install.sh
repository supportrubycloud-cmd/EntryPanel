#!/usr/bin/env bash
set -Eeuo pipefail

REPO="https://github.com/supportrubycloud-cmd/EntryPanel.git"
BRANCH="main"
DIR="/opt/rubycloud"
PORT="3030"

if [[ $EUID -ne 0 ]]; then
    echo "Please run with sudo."
    exit 1
fi

apt-get update -y
apt-get install -y git python3 python3-venv python3-pip

echo "[1/6] Downloading EntryPanel..."
if [[ -d "$DIR/.git" ]]; then
    git -C "$DIR" fetch origin "$BRANCH"
    git -C "$DIR" reset --hard "origin/$BRANCH"
else
    mkdir -p "$DIR"
    git clone --depth 1 --branch "$BRANCH" "$REPO" "$DIR"
fi

cd "$DIR"
for required in banner.txt app.py requirements.txt; do
    [[ -f "$required" ]] || { echo "Missing file: $required"; exit 1; }
done
[[ -f templates/login.html && -f templates/dashboard.html ]] || {
    echo "Missing template files."; exit 1;
}

clear || true
cat banner.txt
echo
echo "========== RUBYCLOUD ENTRY PANEL =========="
echo "[2/6] Admin Account Setup"

read -rp "Admin Username: " ADMIN_USER
[[ "$ADMIN_USER" =~ ^[a-zA-Z0-9_.-]{3,32}$ ]] || {
    echo "Invalid username (3-32 letters, numbers, dot, underscore or hyphen)."
    exit 1
}

while true; do
    read -rsp "Admin Password (minimum 12 characters): " ADMIN_PASS
    echo
    [[ ${#ADMIN_PASS} -ge 12 ]] || { echo "Password too short."; continue; }
    read -rsp "Confirm Password: " ADMIN_CONFIRM
    echo
    [[ "$ADMIN_PASS" == "$ADMIN_CONFIRM" ]] && break
    echo "Passwords do not match."
done

echo "[3/6] Pterodactyl Configuration (leave blank to configure later)"
read -rp "Panel URL: " PTERO_URL
read -rsp "Application API Key: " PTERO_KEY
echo
if [[ -n "$PTERO_URL" && ! "$PTERO_URL" =~ ^https?:// ]]; then
    echo "Panel URL must start with http:// or https://"
    exit 1
fi

echo "[4/6] Installing Python environment..."
python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install --upgrade pip
"$DIR/venv/bin/pip" install -r "$DIR/requirements.txt"

echo "[5/6] Creating secure configuration..."
export ADMIN_USER ADMIN_PASS PTERO_URL PTERO_KEY
"$DIR/venv/bin/python" <<'PY'
import os, secrets
from dotenv import set_key
from werkzeug.security import generate_password_hash

path = "/opt/rubycloud/.env"
values = {
    "SECRET_KEY": secrets.token_urlsafe(48),
    "ADMIN_USERNAME": os.environ["ADMIN_USER"],
    "ADMIN_PASSWORD_HASH": generate_password_hash(os.environ["ADMIN_PASS"]),
    "PTERODACTYL_URL": os.environ["PTERO_URL"].rstrip("/"),
    "PTERODACTYL_API_KEY": os.environ["PTERO_KEY"],
    "COOKIE_SECURE": "false",
}
for key, value in values.items():
    set_key(path, key, value)
os.chmod(path, 0o640)
PY
unset ADMIN_PASS ADMIN_CONFIRM PTERO_KEY

if ! id rubycloud >/dev/null 2>&1; then
    useradd --system --no-create-home --shell /usr/sbin/nologin rubycloud
fi
chown -R root:rubycloud "$DIR"
chmod -R g+rX "$DIR"
chmod 640 "$DIR/.env"

echo "[6/6] Creating system service..."
cat > /etc/systemd/system/rubycloud.service <<EOF
[Unit]
Description=RubyCloud Minecraft Hosting Panel
After=network.target

[Service]
Type=simple
User=rubycloud
Group=rubycloud
WorkingDirectory=$DIR
EnvironmentFile=$DIR/.env
ExecStart=$DIR/venv/bin/gunicorn --workers 2 --bind 0.0.0.0:$PORT app:app
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable rubycloud
systemctl restart rubycloud

if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
    ufw allow "$PORT/tcp"
fi

IP=$(hostname -I | awk '{print $1}')
echo
echo "========== INSTALLATION COMPLETE =========="
echo "Admin URL: http://$IP:$PORT"
echo "Username: $ADMIN_USER"
echo "Password: (the password you entered)"
echo "Service: rubycloud"
echo "Status: systemctl status rubycloud"
echo "Logs: journalctl -u rubycloud -f"
echo "==========================================="
