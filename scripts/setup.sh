#!/bin/bash

# Zoom to Google Drive Migration Setup Script
# This script sets up the migration system on a fresh VPS

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Project directories
PROJECT_ROOT="/opt/zoom-gdrive-migration"
SERVICE_USER="zoom-migration"
LOG_DIR="/var/log/zoom-migration"
DATA_DIR="/var/lib/zoom-migration"

echo -e "${BLUE}=== Zoom to Google Drive Migration Setup ===${NC}"
echo "This script will set up the migration system on this server."
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}Error: This script must be run as root${NC}"
    echo "Please run: sudo $0"
    exit 1
fi

# Function to print status messages
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check system requirements
check_system() {
    print_status "Checking system requirements..."
    
    # Check OS
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        OS=$NAME
        VER=$VERSION_ID
        print_status "Detected OS: $OS $VER"
    else
        print_error "Cannot detect OS version"
        exit 1
    fi
    
    # Check if systemd is available
    if ! command -v systemctl &> /dev/null; then
        print_error "systemd is required but not available"
        exit 1
    fi
    
    # Check available space
    AVAILABLE_SPACE=$(df / | awk 'NR==2 {print $4}')
    REQUIRED_SPACE=10485760  # 10GB in KB
    
    if [ "$AVAILABLE_SPACE" -lt "$REQUIRED_SPACE" ]; then
        print_warning "Less than 10GB free space available. This may not be sufficient for large recordings."
        read -p "Continue anyway? (y/N): " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            exit 1
        fi
    fi
}

# Install system dependencies
install_dependencies() {
    print_status "Installing system dependencies..."
    
    # Update package lists
    if command -v apt-get &> /dev/null; then
        apt-get update
        apt-get install -y \
            python3 python3-pip python3-venv \
            curl wget git \
            sqlite3 \
            cron \
            logrotate \
            supervisor
    elif command -v yum &> /dev/null; then
        yum update -y
        yum install -y \
            python3 python3-pip \
            curl wget git \
            sqlite \
            cronie \
            logrotate \
            supervisor
    else
        print_error "Unsupported package manager. Please install dependencies manually."
        exit 1
    fi
}

# Install rclone
install_rclone() {
    print_status "Installing rclone..."
    
    if command -v rclone &> /dev/null; then
        print_status "rclone is already installed"
        rclone version
    else
        curl https://rclone.org/install.sh | bash
        
        if command -v rclone &> /dev/null; then
            print_status "rclone installed successfully"
            rclone version
        else
            print_error "Failed to install rclone"
            exit 1
        fi
    fi
}

# Create service user
create_service_user() {
    print_status "Creating service user..."
    
    if id "$SERVICE_USER" &>/dev/null; then
        print_status "User $SERVICE_USER already exists"
    else
        useradd --system --home-dir "$DATA_DIR" --create-home --shell /bin/bash "$SERVICE_USER"
        print_status "Created user: $SERVICE_USER"
    fi
}

# Setup directories
setup_directories() {
    print_status "Setting up directories..."
    
    # Create main directories
    mkdir -p "$PROJECT_ROOT"
    mkdir -p "$LOG_DIR"
    mkdir -p "$DATA_DIR"
    mkdir -p "$DATA_DIR/temp"
    mkdir -p "$DATA_DIR/config"
    
    # Set ownership
    chown -R "$SERVICE_USER:$SERVICE_USER" "$DATA_DIR"
    chown -R "$SERVICE_USER:$SERVICE_USER" "$LOG_DIR"
    
    print_status "Directories created and configured"
}

# Install Python dependencies
setup_python_environment() {
    print_status "Setting up Python environment..."
    
    # Copy project files (assumes script is run from project root)
    if [ -f "requirements.txt" ]; then
        cp -r . "$PROJECT_ROOT/"
        chown -R "$SERVICE_USER:$SERVICE_USER" "$PROJECT_ROOT"
    else
        print_error "requirements.txt not found. Please run this script from the project root."
        exit 1
    fi
    
    # Create virtual environment as service user
    sudo -u "$SERVICE_USER" python3 -m venv "$PROJECT_ROOT/venv"
    
    # Install dependencies
    sudo -u "$SERVICE_USER" "$PROJECT_ROOT/venv/bin/pip" install --upgrade pip
    sudo -u "$SERVICE_USER" "$PROJECT_ROOT/venv/bin/pip" install -r "$PROJECT_ROOT/requirements.txt"
    
    print_status "Python environment setup complete"
}

# Setup configuration
setup_configuration() {
    print_status "Setting up configuration..."
    
    # Copy example config if it doesn't exist
    if [ ! -f "$DATA_DIR/config/.env" ]; then
        cp "$PROJECT_ROOT/config/.env.example" "$DATA_DIR/config/.env"
        cp "$PROJECT_ROOT/config/settings.yaml" "$DATA_DIR/config/"
        chown "$SERVICE_USER:$SERVICE_USER" "$DATA_DIR/config/.env"
        chown "$SERVICE_USER:$SERVICE_USER" "$DATA_DIR/config/settings.yaml"
        
        print_warning "Configuration files created in $DATA_DIR/config/"
        print_warning "Please edit $DATA_DIR/config/.env with your API credentials"
    else
        print_status "Configuration files already exist"
    fi
}

# Setup systemd service
setup_systemd_service() {
    print_status "Setting up systemd service..."
    
    cat > /etc/systemd/system/zoom-migration.service << EOF
[Unit]
Description=Zoom to Google Drive Migration Service
After=network.target

[Service]
Type=oneshot
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$PROJECT_ROOT
Environment=PYTHONPATH=$PROJECT_ROOT
ExecStart=$PROJECT_ROOT/venv/bin/python src/main.py
StandardOutput=append:$LOG_DIR/migration.log
StandardError=append:$LOG_DIR/error.log
TimeoutStartSec=3600
TimeoutStopSec=300

[Install]
WantedBy=multi-user.target
EOF

    # Setup timer for daily execution
    cat > /etc/systemd/system/zoom-migration.timer << EOF
[Unit]
Description=Run Zoom Migration Daily
Requires=zoom-migration.service

[Timer]
OnCalendar=daily
Persistent=true
RandomizedDelaySec=300

[Install]
WantedBy=timers.target
EOF

    # Reload systemd and enable timer
    systemctl daemon-reload
    systemctl enable zoom-migration.timer
    
    print_status "Systemd service and timer configured"
}

# Setup log rotation
setup_log_rotation() {
    print_status "Setting up log rotation..."
    
    cat > /etc/logrotate.d/zoom-migration << EOF
$LOG_DIR/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 0644 $SERVICE_USER $SERVICE_USER
    postrotate
        systemctl reload zoom-migration || true
    endscript
}
EOF

    print_status "Log rotation configured"
}

# Initialize database
initialize_database() {
    print_status "Initializing database..."
    
    sudo -u "$SERVICE_USER" \
        env PYTHONPATH="$PROJECT_ROOT" \
        DATABASE_URL="sqlite:///$DATA_DIR/zoom_migration.db" \
        "$PROJECT_ROOT/venv/bin/python" "$PROJECT_ROOT/src/main.py" --init-db
    
    print_status "Database initialized"
}

# Setup rclone configuration
setup_rclone_config() {
    print_status "Setting up rclone configuration..."
    
    RCLONE_CONFIG_DIR="/home/$SERVICE_USER/.config/rclone"
    mkdir -p "$RCLONE_CONFIG_DIR"
    chown -R "$SERVICE_USER:$SERVICE_USER" "/home/$SERVICE_USER/.config"
    
    print_warning "rclone configuration directory created: $RCLONE_CONFIG_DIR"
    print_warning "Please run 'sudo -u $SERVICE_USER rclone config' to configure Google Drive remote"
}

# Create management scripts
create_management_scripts() {
    print_status "Creating management scripts..."
    
    # Migration runner script
    cat > "$PROJECT_ROOT/run_migration.sh" << EOF
#!/bin/bash
cd "$PROJECT_ROOT"
export PYTHONPATH="$PROJECT_ROOT"
export DATABASE_URL="sqlite:///$DATA_DIR/zoom_migration.db"
source venv/bin/activate
exec python src/main.py "\$@"
EOF
    
    chmod +x "$PROJECT_ROOT/run_migration.sh"
    chown "$SERVICE_USER:$SERVICE_USER" "$PROJECT_ROOT/run_migration.sh"
    
    # Status check script
    cat > "$PROJECT_ROOT/check_status.sh" << EOF
#!/bin/bash
cd "$PROJECT_ROOT"
export PYTHONPATH="$PROJECT_ROOT"
export DATABASE_URL="sqlite:///$DATA_DIR/zoom_migration.db"
source venv/bin/activate
exec python src/main.py --status
EOF
    
    chmod +x "$PROJECT_ROOT/check_status.sh"
    chown "$SERVICE_USER:$SERVICE_USER" "$PROJECT_ROOT/check_status.sh"
    
    print_status "Management scripts created"
}

# Main setup function
main() {
    echo "Starting setup process..."
    echo ""
    
    check_system
    install_dependencies
    install_rclone
    create_service_user
    setup_directories
    setup_python_environment
    setup_configuration
    setup_systemd_service
    setup_log_rotation
    initialize_database
    setup_rclone_config
    create_management_scripts
    
    echo ""
    echo -e "${GREEN}=== Setup Complete ===${NC}"
    echo ""
    echo "Next steps:"
    echo "1. Configure API credentials in: $DATA_DIR/config/.env"
    echo "2. Configure Google Drive remote: sudo -u $SERVICE_USER rclone config"
    echo "3. Test the configuration: sudo -u $SERVICE_USER $PROJECT_ROOT/run_migration.sh --dry-run --test-notifications"
    echo "4. Start the daily timer: systemctl start zoom-migration.timer"
    echo ""
    echo "Management commands:"
    echo "- Run migration manually: sudo -u $SERVICE_USER $PROJECT_ROOT/run_migration.sh"
    echo "- Check status: sudo -u $SERVICE_USER $PROJECT_ROOT/check_status.sh"
    echo "- View logs: tail -f $LOG_DIR/migration.log"
    echo "- Check timer status: systemctl status zoom-migration.timer"
    echo ""
}

# Run main function
main