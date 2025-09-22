#!/bin/bash
# Zoom to Google Drive Migration - Custom VPS Deployment for newdev@5.161.192.255

set -e  # Exit on any error

# VPS Configuration
VPS_HOST="5.161.192.255"
VPS_USER="newdev"
PROJECT_NAME="Zoom-call-recording-to-Google-Drive"
REMOTE_DIR="/home/$VPS_USER/$PROJECT_NAME"

echo "🚀 Deploying Zoom Migration System to VPS"
echo "=========================================="
echo "Host: $VPS_HOST"
echo "User: $VPS_USER"
echo "Remote Directory: $REMOTE_DIR"
echo ""

# Step 1: Copy files to VPS
echo "📁 Step 1: Copying files to VPS..."
rsync -avz --exclude='*.pyc' \
           --exclude='__pycache__' \
           --exclude='.git' \
           --exclude='venv' \
           --exclude='*.log' \
           --exclude='temp/' \
           --exclude='data/' \
           . "$VPS_USER@$VPS_HOST:$REMOTE_DIR/"

echo "✅ Files copied successfully!"

# Step 2: Run setup on VPS
echo ""
echo "🔧 Step 2: Setting up environment on VPS..."

ssh "$VPS_USER@$VPS_HOST" << 'EOF'
cd ~/Zoom-call-recording-to-Google-Drive

echo "📦 Installing system dependencies..."
sudo apt update
sudo apt install -y python3 python3-pip python3-venv

echo "🐍 Creating Python virtual environment..."
python3 -m venv zoom_migration_env
source zoom_migration_env/bin/activate

echo "📚 Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "📁 Creating necessary directories..."
mkdir -p data temp config logs

echo "🔒 Setting proper permissions..."
chmod +x *.py
chmod +x *.sh

echo "✅ VPS setup completed!"
EOF

echo ""
echo "🎉 Deployment completed successfully!"
echo ""
echo "📋 Next Steps:"
echo "1. Copy your .env file to the VPS"
echo "2. Copy your Google Drive credentials"
echo "3. Test the system"
echo ""
echo "Run these commands to complete setup:"
echo "scp config/.env $VPS_USER@$VPS_HOST:$REMOTE_DIR/config/"
echo "scp config/google_drive_credentials.json $VPS_USER@$VPS_HOST:$REMOTE_DIR/config/"
echo ""