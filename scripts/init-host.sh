#!/usr/bin/env bash
set -euo pipefail

# Prepares host directories, Vikunja UID/GID 1000 ownership, and initial .env file.
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${REPO_DIR}/data"
BACKUP_DIR="${REPO_DIR}/backups"
ENV_FILE="${REPO_DIR}/.env"
ENV_EXAMPLE="${REPO_DIR}/.env.example"

echo "==> Creating data and backup directories under ${REPO_DIR}"
mkdir -p "${DATA_DIR}/db" "${DATA_DIR}/files" "${BACKUP_DIR}"

echo "==> Setting ownership of ./data to 1000:1000 (required by Vikunja container)"
if [ "$(id -u)" -eq 0 ]; then
  chown -R 1000:1000 "${DATA_DIR}"
elif command -v sudo >/dev/null 2>&1; then
  sudo chown -R 1000:1000 "${DATA_DIR}"
else
  echo "WARNING: Not running as root and 'sudo' is unavailable."
  echo "         Please run manually: chown -R 1000:1000 \"${DATA_DIR}\""
fi

generate_hex() {
  local byte_len="$1"
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex "${byte_len}"
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c "import secrets; print(secrets.token_hex(${byte_len}))"
  else
    echo "ERROR: Neither 'openssl' nor 'python3' is available to generate random secrets." >&2
    exit 1
  fi
}

if [ ! -f "${ENV_FILE}" ]; then
  if [ -f "${ENV_EXAMPLE}" ]; then
    echo "==> Generating .env from .env.example with random secrets"
    cp "${ENV_EXAMPLE}" "${ENV_FILE}"

    JWT_SECRET="$(generate_hex 32)"
    FEED_TOKEN="$(generate_hex 24)"

    python3 - "${ENV_FILE}" "${JWT_SECRET}" "${FEED_TOKEN}" <<'PY'
import re
import sys
from pathlib import Path

env_path = Path(sys.argv[1])
jwt_secret = sys.argv[2]
feed_token = sys.argv[3]

content = env_path.read_text(encoding="utf-8")
content = re.sub(
    r"^VIKUNJA_JWT_SECRET=.*$",
    f"VIKUNJA_JWT_SECRET={jwt_secret}",
    content,
    flags=re.MULTILINE,
)
content = re.sub(
    r"^ICS_FEED_TOKEN=.*$",
    f"ICS_FEED_TOKEN={feed_token}",
    content,
    flags=re.MULTILINE,
)
env_path.write_text(content, encoding="utf-8")
PY

    chmod 600 "${ENV_FILE}"
    echo "==> Created ${ENV_FILE} (mode 600)"
    echo "    Next: review VIKUNJA_PUBLIC_URL and TZ in .env, then run 'docker compose up -d'"
  else
    echo "WARNING: ${ENV_EXAMPLE} not found; skipping .env generation."
  fi
else
  echo "==> ${ENV_FILE} already exists; leaving it untouched."
fi

echo "==> Host initialization complete."
