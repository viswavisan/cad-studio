#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# PROJECT CONFIGURATION (Hardcode / edit these for each project)
# ==============================================================================
BRANCH="main"
DOMAIN="cadstudio.duckdns.org"
PORT="5000"
WORKERS="1"
BIND_HOST="0.0.0.0"

# Leave blank ("") to auto-detect from repo directory / current user / repo files
PROJECT_NAME=""   # e.g. universal-ir-remote
APP_DIR=""        # e.g. /home/opc/universal-IR-remote
APP_MODULE=""     # e.g. app:app
APP_USER=""       # e.g. opc
APP_GROUP=""      # e.g. opc
SKIP_NGINX="false"

# ==============================================================================
# Dynamic Project Installer (Git Pull + Venv + Systemd Service + Nginx Conf)
# ==============================================================================

APP_USER="${APP_USER:-$(whoami)}"
APP_GROUP="${APP_GROUP:-$(id -gn "${APP_USER}")}"
DOMAIN="${DOMAIN:-_}"

# Resolve project directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DETECTED_ROOT="$(git -C "${SCRIPT_DIR}" rev-parse --show-toplevel 2>/dev/null || true)"

if [ -z "${APP_DIR}" ]; then
  APP_DIR="${DETECTED_ROOT:-$(pwd)}"
fi

if [ -z "${PROJECT_NAME}" ]; then
  PROJECT_NAME="$(basename "${APP_DIR}" | tr '[:upper:]' '[:lower:]' | sed 's/[^a-z0-9._-]/-/g')"
fi

SERVICE_NAME="${PROJECT_NAME}.service"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}"

# ------------------------------------------------------------------------------
# 1. Pull Latest Changes
# ------------------------------------------------------------------------------
if [ ! -d "${APP_DIR}/.git" ]; then
  echo "Error: ${APP_DIR} is not a git repository." >&2
  exit 1
fi

CURRENT_BRANCH="$(git -C "${APP_DIR}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "main")"
TARGET_BRANCH="${BRANCH:-${CURRENT_BRANCH}}"
echo "Pulling latest changes in ${APP_DIR} (${TARGET_BRANCH})..."
git -C "${APP_DIR}" pull origin "${TARGET_BRANCH}"

cd "${APP_DIR}"

# ------------------------------------------------------------------------------
# 2. Setup Python Virtual Environment & Install Dependencies
# ------------------------------------------------------------------------------
PYTHON_BIN="$(command -v python3 || command -v python || true)"
if [ -z "${PYTHON_BIN}" ]; then
  echo "Error: python3/python not found in PATH." >&2
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment at ${APP_DIR}/.venv..."
  "${PYTHON_BIN}" -m venv .venv
else
  echo "Virtual environment already exists at ${APP_DIR}/.venv."
fi

# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
if [ -f "requirements.txt" ]; then
  pip install -r requirements.txt
elif [ -f "pyproject.toml" ]; then
  pip install .
else
  echo "Warning: No requirements.txt or pyproject.toml found, skipping dependency install."
fi

# ------------------------------------------------------------------------------
# 3. Auto-detect Entrypoint & Build ExecStart
# ------------------------------------------------------------------------------
if [ -z "${APP_MODULE}" ]; then
  for candidate in app main server asgi wsgi; do
    if [ -f "${APP_DIR}/${candidate}.py" ]; then
      if grep -qE "^[[:space:]]*application[[:space:]]*=" "${APP_DIR}/${candidate}.py"; then
        APP_MODULE="${candidate}:application"
        break
      elif grep -qE "(FastAPI|Flask|Starlette|^[[:space:]]*app[[:space:]]*=)" "${APP_DIR}/${candidate}.py"; then
        APP_MODULE="${candidate}:app"
        break
      fi
    fi
  done
  APP_MODULE="${APP_MODULE:-app:app}"
fi

if [ -x "${APP_DIR}/.venv/bin/uvicorn" ]; then
  EXEC_START="${APP_DIR}/.venv/bin/uvicorn ${APP_MODULE} --host ${BIND_HOST} --port ${PORT} --workers ${WORKERS}"
elif [ -x "${APP_DIR}/.venv/bin/gunicorn" ]; then
  EXEC_START="${APP_DIR}/.venv/bin/gunicorn ${APP_MODULE} --bind ${BIND_HOST}:${PORT} --workers ${WORKERS}"
else
  ENTRY_SCRIPT="${APP_MODULE%%:*}.py"
  EXEC_START="${APP_DIR}/.venv/bin/python3 ${APP_DIR}/${ENTRY_SCRIPT}"
fi

# ------------------------------------------------------------------------------
# 4. Create / Overwrite Systemd Service File
# ------------------------------------------------------------------------------
if [ -f "${SERVICE_FILE}" ]; then
  echo "Overwriting existing systemd service at ${SERVICE_FILE}..."
else
  echo "Creating systemd service at ${SERVICE_FILE}..."
fi

sudo tee "${SERVICE_FILE}" > /dev/null <<EOF
[Unit]
Description=${PROJECT_NAME} Service
After=network.target

[Service]
User=${APP_USER}
Group=${APP_GROUP}
WorkingDirectory=${APP_DIR}
Environment="PATH=${APP_DIR}/.venv/bin"
ExecStart=${EXEC_START}
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable "${SERVICE_NAME}"
sudo systemctl restart "${SERVICE_NAME}"

# ------------------------------------------------------------------------------
# 5. Create / Overwrite Nginx Reverse Proxy Config File
# ------------------------------------------------------------------------------
if [ "${SKIP_NGINX}" != "true" ]; then
  if command -v nginx >/dev/null 2>&1; then
    NGINX_CONF=""
    NGINX_LINK=""

    if grep -q "sites-enabled" /etc/nginx/nginx.conf 2>/dev/null && [ -d "/etc/nginx/sites-available" ] && [ -d "/etc/nginx/sites-enabled" ]; then
      NGINX_CONF="/etc/nginx/sites-available/${PROJECT_NAME}.conf"
      NGINX_LINK="/etc/nginx/sites-enabled/${PROJECT_NAME}.conf"
    elif [ -d "/etc/nginx/conf.d" ]; then
      NGINX_CONF="/etc/nginx/conf.d/${PROJECT_NAME}.conf"
    fi

    if [ -n "${NGINX_CONF}" ]; then
      if [ -f "${NGINX_CONF}" ]; then
        echo "Overwriting existing Nginx config at ${NGINX_CONF}..."
      else
        echo "Creating Nginx config at ${NGINX_CONF}..."
      fi

      sudo tee "${NGINX_CONF}" > /dev/null <<EOF
server {
    listen 80;
    server_name ${DOMAIN};

    location / {
        proxy_pass http://127.0.0.1:${PORT};

        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;

        # WebSocket Streaming Support
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
    }
}
EOF

      if [ -n "${NGINX_LINK}" ]; then
        sudo ln -sf "${NGINX_CONF}" "${NGINX_LINK}"
      fi

      # Allow Nginx reverse proxy connections under SELinux (Oracle Linux / RHEL)
      if command -v getenforce >/dev/null 2>&1 && [ "$(getenforce 2>/dev/null || true)" = "Enforcing" ]; then
        sudo setsebool -P httpd_can_network_connect 1 || true
      fi

      sudo nginx -t
      sudo systemctl enable nginx
      if sudo systemctl is-active --quiet nginx; then
        sudo systemctl reload nginx
      else
        sudo systemctl start nginx
      fi

      # ------------------------------------------------------------------------
      # 6. SSL Certificate (Certbot)
      # ------------------------------------------------------------------------
      if [ "${DOMAIN}" != "_" ] && command -v certbot >/dev/null 2>&1; then
        sudo certbot --nginx -d "${DOMAIN}"
      fi
    else
      echo "Warning: Could not find /etc/nginx/conf.d or /etc/nginx/sites-available. Skipping Nginx conf."
    fi
  else
    echo "Nginx is not installed. Skipping Nginx configuration."
  fi
fi

echo ""
echo "============================================================"
echo "Deployment complete!"
echo "  Project:  ${PROJECT_NAME}"
echo "  Dir:      ${APP_DIR}"
echo "  Service:  ${SERVICE_FILE} (${EXEC_START})"
if [ "${SKIP_NGINX}" != "true" ] && [ -n "${NGINX_CONF:-}" ]; then
  echo "  Nginx:    ${NGINX_CONF} (server_name: ${DOMAIN} -> 127.0.0.1:${PORT})"
fi
echo "============================================================"
sudo systemctl status "${SERVICE_NAME}" --no-pager
