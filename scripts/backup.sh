#!/usr/bin/env bash
set -euo pipefail

# Safe daily SQLite + attachments backup for Vikunja with retention pruning.
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_PATH="${REPO_DIR}/data/db/vikunja.db"
FILES_DIR="${REPO_DIR}/data/files"
BACKUP_DIR="${REPO_DIR}/backups"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
DATE_STAMP="$(date +%Y-%m-%d)"
ARCHIVE_PATH="${BACKUP_DIR}/vikunja-backup-${DATE_STAMP}.tar.gz"

mkdir -p "${BACKUP_DIR}"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

if [ ! -f "${DB_PATH}" ]; then
  echo "ERROR: SQLite database not found at ${DB_PATH}" >&2
  exit 1
fi

echo "==> Creating safe online snapshot of ${DB_PATH}"
if command -v sqlite3 >/dev/null 2>&1; then
  sqlite3 "${DB_PATH}" ".backup '${TMP_DIR}/vikunja.db'"
elif command -v python3 >/dev/null 2>&1; then
  python3 - "${DB_PATH}" "${TMP_DIR}/vikunja.db" <<'PY'
import sqlite3
import sys

src_path, dst_path = sys.argv[1], sys.argv[2]
with sqlite3.connect(src_path) as src, sqlite3.connect(dst_path) as dst:
    src.backup(dst)
PY
else
  echo "WARNING: Neither 'sqlite3' nor 'python3' found; falling back to file copy."
  cp -a "${DB_PATH}" "${TMP_DIR}/vikunja.db"
fi

if [ -d "${FILES_DIR}" ]; then
  echo "==> Including attachments from ${FILES_DIR}"
  cp -a "${FILES_DIR}" "${TMP_DIR}/files"
fi

echo "==> Writing archive ${ARCHIVE_PATH}"
tar -czf "${ARCHIVE_PATH}" -C "${TMP_DIR}" .

echo "==> Pruning backups older than ${RETENTION_DAYS} days"
find "${BACKUP_DIR}" -maxdepth 1 -name "vikunja-backup-*.tar.gz" -type f -mtime +"${RETENTION_DAYS}" -delete

ARCHIVE_SIZE="$(du -h "${ARCHIVE_PATH}" | awk '{print $1}')"
echo "==> Backup complete: ${ARCHIVE_PATH} (${ARCHIVE_SIZE})"
