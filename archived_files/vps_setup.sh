#!/bin/bash
# Simple VPS Setup Script - Run this on the VPS

echo "🔧 Setting up Zoom Migration System on VPS..."
echo "============================================="

# Navigate to project directory
cd ~/Zoom-call-recording-to-Google-Drive

echo "📦 Installing system dependencies..."
sudo apt update
sudo apt install -y python3 python3-pip python3-venv

echo "🐍 Creating Python virtual environment..."
python3 -m venv zoom_migration_env

echo "📚 Activating environment and installing dependencies..."
source zoom_migration_env/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "📁 Creating necessary directories..."
mkdir -p data temp logs

echo "🔒 Setting proper permissions..."
chmod +x *.py *.sh

echo "🧪 Testing the setup..."
source zoom_migration_env/bin/activate
python3 test_google_drive_service_account.py

echo ""
echo "✅ VPS setup completed successfully!"
echo ""
echo "📋 Available commands:"
echo "  • Test system: source zoom_migration_env/bin/activate && python3 test_simple_migration.py"
echo "  • Run migration: source zoom_migration_env/bin/activate && python3 copy_files_safely.py"
echo "  • Production run: ./run_production.sh"
echo ""