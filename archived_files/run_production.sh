#!/bin/bash
# Quick production run script for VPS

# Activate virtual environment
source /home/ubuntu/Zoom-call-recording-to-Google-Drive/zoom_migration_env/bin/activate

# Change to project directory
cd /home/ubuntu/Zoom-call-recording-to-Google-Drive

# Set production mode
export DRY_RUN_MODE=false
export DISABLE_FILE_OPERATIONS=false
export DISABLE_ZOOM_DELETION=false

# Run the migration
echo "🚀 Starting production migration run..."
echo "======================================"
echo "⚠️  PRODUCTION MODE: Files will be migrated and deleted from Zoom"
echo "======================================"

# Log start time
echo "Migration started at: $(date)" >> logs/production_runs.log

# Run migration with logging
python3 src/main.py 2>&1 | tee -a logs/production_runs.log

# Log end time
echo "Migration completed at: $(date)" >> logs/production_runs.log
echo "----------------------------------------" >> logs/production_runs.log

echo "✅ Production run completed!"
echo "📋 Check logs/production_runs.log for details"