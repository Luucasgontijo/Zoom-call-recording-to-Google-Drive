#!/bin/bash
# Zoom to Google Drive Migration - VPS Production Deployment Script

set -e  # Exit on any error

echo "🚀 Starting VPS Production Deployment..."
echo "========================================"

# Configuration
PROJECT_DIR="/home/ubuntu/Zoom-call-recording-to-Google-Drive"
VENV_DIR="$PROJECT_DIR/zoom_migration_env"
SERVICE_NAME="zoom-migration"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Helper functions
log_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

log_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

log_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

log_error() {
    echo -e "${RED}❌ $1${NC}"
}

# Check if running as correct user
if [ "$USER" != "ubuntu" ]; then
    log_warning "This script should be run as the 'ubuntu' user"
    log_info "Switch to ubuntu user: sudo su - ubuntu"
fi

# Step 1: System Dependencies
log_info "Installing system dependencies..."
sudo apt update
sudo apt install -y python3 python3-pip python3-venv git curl wget unzip cron

# Install rclone if not present
if ! command -v rclone &> /dev/null; then
    log_info "Installing rclone..."
    curl https://rclone.org/install.sh | sudo bash
fi

log_success "System dependencies installed"

# Step 2: Clone repository (if not exists)
if [ ! -d "$PROJECT_DIR" ]; then
    log_info "Cloning repository..."
    git clone https://github.com/Luucasgontijo/Zoom-call-recording-to-Google-Drive.git $PROJECT_DIR
    cd $PROJECT_DIR
else
    log_info "Repository already exists, updating..."
    cd $PROJECT_DIR
    git pull origin main
fi

log_success "Repository ready"

# Step 3: Python environment setup
log_info "Setting up Python virtual environment..."

if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv $VENV_DIR
fi

source $VENV_DIR/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

log_success "Python environment ready"

# Step 4: Create necessary directories
log_info "Creating directories..."
mkdir -p logs
mkdir -p temp
mkdir -p data
mkdir -p config

# Set permissions
chmod 755 logs temp data
chmod 700 config  # More restrictive for config

log_success "Directories created"

# Step 5: Configuration check
log_info "Checking configuration files..."

if [ ! -f "config/.env" ]; then
    log_error "config/.env file not found!"
    log_info "Please create config/.env with your credentials"
    log_info "You can copy from your local machine using:"
    log_info "scp config/.env ubuntu@your-vps:$PROJECT_DIR/config/"
    exit 1
fi

if [ ! -f "config/oauth_credentials.json" ]; then
    log_error "config/oauth_credentials.json file not found!"
    log_info "Please copy your Google OAuth credentials:"
    log_info "scp config/oauth_credentials.json ubuntu@your-vps:$PROJECT_DIR/config/"
    exit 1
fi

# Set secure permissions on config files
chmod 600 config/.env
chmod 600 config/oauth_credentials.json
if [ -f "config/drive_token.json" ]; then
    chmod 600 config/drive_token.json
fi

log_success "Configuration files secured"

# Step 6: Test the system
log_info "Testing system functionality..."

if python3 test_simple_migration.py; then
    log_success "System test passed!"
else
    log_error "System test failed!"
    log_info "Check the error messages above and fix configuration"
    exit 1
fi

# Step 7: Deployment method selection
echo ""
echo "🚀 Choose deployment method:"
echo "============================"
echo "1) Manual run (run once now)"
echo "2) Cron job (scheduled daily)"
echo "3) Systemd service (always available)"
echo ""
read -p "Enter your choice (1-3): " deployment_choice

case $deployment_choice in
    1)
        log_info "Starting manual migration run..."
        python3 src/main.py
        log_success "Manual run completed!"
        ;;
    2)
        log_info "Setting up cron job for daily execution..."
        
        # Create cron job for daily execution at 2 AM
        CRON_COMMAND="0 2 * * * cd $PROJECT_DIR && $VENV_DIR/bin/python src/main.py >> logs/migration.log 2>&1"
        
        # Add to crontab
        (crontab -l 2>/dev/null || true; echo "$CRON_COMMAND") | crontab -
        
        log_success "Cron job installed! Migration will run daily at 2 AM"
        log_info "View cron jobs: crontab -l"
        log_info "View logs: tail -f $PROJECT_DIR/logs/migration.log"
        ;;
    3)
        log_info "Setting up systemd service..."
        
        # Copy service file
        sudo cp deployment/zoom-migration.service /etc/systemd/system/
        
        # Update service file with correct paths
        sudo sed -i "s|/home/ubuntu/Zoom-call-recording-to-Google-Drive|$PROJECT_DIR|g" /etc/systemd/system/zoom-migration.service
        
        # Reload systemd and enable service
        sudo systemctl daemon-reload
        sudo systemctl enable zoom-migration
        
        log_success "Systemd service installed!"
        log_info "Start service: sudo systemctl start zoom-migration"
        log_info "Check status: sudo systemctl status zoom-migration"
        log_info "View logs: sudo journalctl -u zoom-migration -f"
        ;;
    *)
        log_error "Invalid choice. Please run the script again."
        exit 1
        ;;
esac

# Step 8: Final instructions
echo ""
echo "🎉 VPS Deployment Complete!"
echo "============================"
echo ""
log_success "Your Zoom to Google Drive migration system is ready!"
echo ""
echo "📋 Important next steps:"
echo "  1. Monitor the first migration run carefully"
echo "  2. Check logs regularly: tail -f logs/migration.log"
echo "  3. Monitor VPS disk space during large migrations"
echo "  4. Set up Slack notifications for alerts"
echo ""
echo "📁 Key files and directories:"
echo "  • Configuration: $PROJECT_DIR/config/"
echo "  • Logs: $PROJECT_DIR/logs/"
echo "  • Database: $PROJECT_DIR/data/"
echo "  • Temp files: $PROJECT_DIR/temp/"
echo ""
echo "🔧 Useful commands:"
echo "  • View logs: tail -f logs/migration.log"
echo "  • Test system: python3 test_simple_migration.py"
echo "  • Manual run: python3 src/main.py"
echo "  • Check disk space: df -h"
echo ""

if [ "$deployment_choice" = "2" ]; then
    echo "⏰ Cron job configured for daily execution at 2 AM"
    echo "   Next run: $(date -d 'tomorrow 02:00' '+%Y-%m-%d %H:%M')"
elif [ "$deployment_choice" = "3" ]; then
    echo "🔄 Systemd service ready"
    echo "   Start now: sudo systemctl start zoom-migration"
fi

echo ""
log_warning "Remember to:"
echo "  • Set DRY_RUN_MODE=false in config/.env for production"
echo "  • Monitor the first few runs carefully"
echo "  • Keep backups of important data"
echo ""

log_success "Deployment complete! 🚀"