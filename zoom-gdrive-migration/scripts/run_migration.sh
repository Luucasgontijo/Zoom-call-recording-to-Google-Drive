#!/bin/bash

# Migration runner script
# This script is called by cron or systemd to run the migration

PROJECT_ROOT="/opt/zoom-gdrive-migration"
DATA_DIR="/var/lib/zoom-migration"
LOG_FILE="/var/log/zoom-migration/cron.log"

# Change to project directory
cd "$PROJECT_ROOT" || exit 1

# Set environment variables
export PYTHONPATH="$PROJECT_ROOT"
export DATABASE_URL="sqlite://$DATA_DIR/zoom_migration.db"

# Load configuration from data directory
if [ -f "$DATA_DIR/config/.env" ]; then
    source "$DATA_DIR/config/.env"
fi

# Activate virtual environment
source venv/bin/activate

# Log start time
echo "$(date): Starting migration run" >> "$LOG_FILE"

# Run migration with error handling
if python src/main.py "$@"; then
    echo "$(date): Migration completed successfully" >> "$LOG_FILE"
    exit 0
else
    exit_code=$?
    echo "$(date): Migration failed with exit code $exit_code" >> "$LOG_FILE"
    exit $exit_code
fi