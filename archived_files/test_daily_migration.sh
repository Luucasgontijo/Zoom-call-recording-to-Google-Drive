#!/bin/bash
"""
Test Daily Migration Script
Run this to test the daily migration manually before setting up the cron job
"""

PROJECT_DIR="/home/newdev/Zoom-call-recording-to-Google-Drive"
VENV_PATH="$PROJECT_DIR/zoom_migration_env"
PYTHON_PATH="$VENV_PATH/bin/python3"
SCRIPT_PATH="$PROJECT_DIR/daily_production_migration.py"

echo "🧪 TESTING DAILY MIGRATION"
echo "=" * 30
echo "📁 Project Directory: $PROJECT_DIR"
echo "🐍 Python: $PYTHON_PATH"
echo "📝 Script: $SCRIPT_PATH"
echo

cd $PROJECT_DIR

# Activate virtual environment and run the script
echo "🔄 Starting test migration..."
echo "📊 This will check yesterday's recordings and send Slack notifications"
echo

source $VENV_PATH/bin/activate
$PYTHON_PATH $SCRIPT_PATH

echo
echo "🎉 Test completed!"
echo "📊 Check your #tech-slack-app channel for notifications"