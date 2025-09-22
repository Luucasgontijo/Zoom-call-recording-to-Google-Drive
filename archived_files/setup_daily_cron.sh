#!/bin/bash
"""
Setup Daily Cron Job for Zoom Migration
This script sets up the daily migration to run at midnight EST
"""

# Get the absolute path to the project directory
PROJECT_DIR="/home/newdev/Zoom-call-recording-to-Google-Drive"
VENV_PATH="$PROJECT_DIR/zoom_migration_env"
PYTHON_PATH="$VENV_PATH/bin/python3"
SCRIPT_PATH="$PROJECT_DIR/daily_production_migration.py"
LOG_PATH="$PROJECT_DIR/daily_migration.log"

# Create the cron job entry
# Runs daily at midnight EST (5 AM UTC)
CRON_JOB="0 5 * * * cd $PROJECT_DIR && $PYTHON_PATH $SCRIPT_PATH >> $LOG_PATH 2>&1"

echo "🔧 Setting up daily Zoom migration cron job..."
echo "📅 Schedule: Every day at midnight EST (5 AM UTC)"
echo "📁 Project Directory: $PROJECT_DIR"
echo "🐍 Python: $PYTHON_PATH"
echo "📝 Script: $SCRIPT_PATH"
echo "📊 Logs: $LOG_PATH"
echo

# Check if cron job already exists
if crontab -l 2>/dev/null | grep -q "daily_production_migration.py"; then
    echo "⚠️  Cron job already exists. Removing old one..."
    crontab -l 2>/dev/null | grep -v "daily_production_migration.py" | crontab -
fi

# Add the new cron job
echo "➕ Adding new cron job..."
(crontab -l 2>/dev/null; echo "$CRON_JOB") | crontab -

# Verify the cron job was added
echo "✅ Cron job added successfully!"
echo
echo "📋 Current cron jobs:"
crontab -l

echo
echo "🎉 Daily migration is now scheduled!"
echo "📅 Next run: Tomorrow at midnight EST"
echo "📊 Check logs: tail -f $LOG_PATH"
echo "🔧 Edit cron jobs: crontab -e"
echo "❌ Remove cron job: crontab -l | grep -v daily_production_migration.py | crontab -"