#!/bin/bash

# Deployment script for Zoom to Google Drive Migration
# This script handles updates and deployments

set -e

# Configuration
PROJECT_ROOT="/opt/zoom-gdrive-migration"
SERVICE_USER="zoom-migration"
BACKUP_DIR="/var/backups/zoom-migration"
REPO_URL="https://github.com/your-username/zoom-gdrive-migration.git"  # Update this

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
check_root() {
    if [ "$EUID" -ne 0 ]; then
        print_error "This script must be run as root"
        exit 1
    fi
}

# Create backup
create_backup() {
    print_status "Creating backup..."
    
    TIMESTAMP=$(date +%Y%m%d_%H%M%S)
    BACKUP_PATH="$BACKUP_DIR/backup_$TIMESTAMP"
    
    mkdir -p "$BACKUP_PATH"
    
    # Backup project files
    if [ -d "$PROJECT_ROOT" ]; then
        cp -r "$PROJECT_ROOT" "$BACKUP_PATH/project"
    fi
    
    # Backup database
    if [ -f "/var/lib/zoom-migration/zoom_migration.db" ]; then
        cp "/var/lib/zoom-migration/zoom_migration.db" "$BACKUP_PATH/"
    fi
    
    # Backup configuration
    if [ -d "/var/lib/zoom-migration/config" ]; then
        cp -r "/var/lib/zoom-migration/config" "$BACKUP_PATH/"
    fi
    
    print_status "Backup created: $BACKUP_PATH"
}

# Stop services
stop_services() {
    print_status "Stopping services..."
    
    systemctl stop zoom-migration.timer || true
    systemctl stop zoom-migration.service || true
    
    print_status "Services stopped"
}

# Start services
start_services() {
    print_status "Starting services..."
    
    systemctl daemon-reload
    systemctl start zoom-migration.timer
    systemctl enable zoom-migration.timer
    
    print_status "Services started"
}

# Update from git
update_from_git() {
    print_status "Updating from git repository..."
    
    if [ ! -d "$PROJECT_ROOT/.git" ]; then
        print_warning "Not a git repository. Cloning fresh..."
        rm -rf "$PROJECT_ROOT"
        git clone "$REPO_URL" "$PROJECT_ROOT"
    else
        cd "$PROJECT_ROOT"
        git fetch origin
        git reset --hard origin/main
    fi
    
    chown -R "$SERVICE_USER:$SERVICE_USER" "$PROJECT_ROOT"
    print_status "Code updated from repository"
}

# Update dependencies
update_dependencies() {
    print_status "Updating Python dependencies..."
    
    sudo -u "$SERVICE_USER" "$PROJECT_ROOT/venv/bin/pip" install --upgrade pip
    sudo -u "$SERVICE_USER" "$PROJECT_ROOT/venv/bin/pip" install -r "$PROJECT_ROOT/requirements.txt" --upgrade
    
    print_status "Dependencies updated"
}

# Run database migrations (if any)
run_migrations() {
    print_status "Running database migrations..."
    
    # For now, we don't have migrations, but this is where they would go
    # sudo -u "$SERVICE_USER" \
    #     env PYTHONPATH="$PROJECT_ROOT" \
    #     DATABASE_URL="sqlite:///var/lib/zoom-migration/zoom_migration.db" \
    #     "$PROJECT_ROOT/venv/bin/python" "$PROJECT_ROOT/src/database/migrations.py"
    
    print_status "Database migrations completed"
}

# Test deployment
test_deployment() {
    print_status "Testing deployment..."
    
    # Test configuration
    sudo -u "$SERVICE_USER" \
        env PYTHONPATH="$PROJECT_ROOT" \
        DATABASE_URL="sqlite:///var/lib/zoom-migration/zoom_migration.db" \
        "$PROJECT_ROOT/venv/bin/python" "$PROJECT_ROOT/src/main.py" --dry-run --limit 1
    
    if [ $? -eq 0 ]; then
        print_status "Deployment test passed"
    else
        print_error "Deployment test failed"
        return 1
    fi
}

# Show deployment status
show_status() {
    echo -e "${BLUE}=== Deployment Status ===${NC}"
    echo ""
    
    # Git status
    if [ -d "$PROJECT_ROOT/.git" ]; then
        cd "$PROJECT_ROOT"
        echo "Git branch: $(git branch --show-current)"
        echo "Last commit: $(git log -1 --pretty=format:'%h - %s (%cr)')"
    else
        echo "Git: Not a repository"
    fi
    echo ""
    
    # Service status
    echo "Service status:"
    systemctl is-active zoom-migration.timer && echo "  Timer: Active" || echo "  Timer: Inactive"
    systemctl is-enabled zoom-migration.timer && echo "  Timer: Enabled" || echo "  Timer: Disabled"
    echo ""
    
    # Recent logs
    echo "Recent log entries:"
    tail -5 /var/log/zoom-migration/migration.log 2>/dev/null || echo "  No logs found"
    echo ""
    
    # Disk usage
    echo "Disk usage:"
    echo "  Project: $(du -sh $PROJECT_ROOT 2>/dev/null | cut -f1 || echo 'Unknown')"
    echo "  Data: $(du -sh /var/lib/zoom-migration 2>/dev/null | cut -f1 || echo 'Unknown')"
    echo "  Logs: $(du -sh /var/log/zoom-migration 2>/dev/null | cut -f1 || echo 'Unknown')"
    echo "  Temp: $(du -sh /var/lib/zoom-migration/temp 2>/dev/null | cut -f1 || echo 'Unknown')"
}

# Rollback to previous backup
rollback() {
    print_warning "Rolling back to previous backup..."
    
    LATEST_BACKUP=$(ls -1t "$BACKUP_DIR" | head -1)
    
    if [ -z "$LATEST_BACKUP" ]; then
        print_error "No backups found"
        exit 1
    fi
    
    BACKUP_PATH="$BACKUP_DIR/$LATEST_BACKUP"
    print_status "Rolling back to: $BACKUP_PATH"
    
    # Stop services
    stop_services
    
    # Restore files
    if [ -d "$BACKUP_PATH/project" ]; then
        rm -rf "$PROJECT_ROOT"
        cp -r "$BACKUP_PATH/project" "$PROJECT_ROOT"
        chown -R "$SERVICE_USER:$SERVICE_USER" "$PROJECT_ROOT"
    fi
    
    # Restore database
    if [ -f "$BACKUP_PATH/zoom_migration.db" ]; then
        cp "$BACKUP_PATH/zoom_migration.db" "/var/lib/zoom-migration/"
        chown "$SERVICE_USER:$SERVICE_USER" "/var/lib/zoom-migration/zoom_migration.db"
    fi
    
    # Start services
    start_services
    
    print_status "Rollback completed"
}

# Clean old backups
clean_backups() {
    print_status "Cleaning old backups..."
    
    # Keep last 10 backups
    cd "$BACKUP_DIR" 2>/dev/null || return 0
    ls -1t | tail -n +11 | xargs -r rm -rf
    
    print_status "Old backups cleaned"
}

# Main deployment function
deploy() {
    print_status "Starting deployment..."
    
    create_backup
    stop_services
    
    if [ "$1" == "git" ]; then
        update_from_git
    fi
    
    update_dependencies
    run_migrations
    
    # Test before starting services
    if test_deployment; then
        start_services
        clean_backups
        print_status "Deployment completed successfully"
    else
        print_error "Deployment failed tests. Rolling back..."
        rollback
        exit 1
    fi
}

# Usage information
usage() {
    echo "Usage: $0 {deploy|deploy-git|status|rollback|test|stop|start|restart}"
    echo ""
    echo "Commands:"
    echo "  deploy      - Deploy with dependency updates only"
    echo "  deploy-git  - Deploy with git update and dependency updates"
    echo "  status      - Show deployment status"
    echo "  rollback    - Rollback to previous backup"
    echo "  test        - Test current deployment"
    echo "  stop        - Stop services"
    echo "  start       - Start services"
    echo "  restart     - Restart services"
    echo ""
}

# Main script logic
main() {
    check_root
    
    case "${1:-}" in
        deploy)
            deploy
            ;;
        deploy-git)
            deploy git
            ;;
        status)
            show_status
            ;;
        rollback)
            rollback
            ;;
        test)
            test_deployment
            ;;
        stop)
            stop_services
            ;;
        start)
            start_services
            ;;
        restart)
            stop_services
            sleep 2
            start_services
            ;;
        *)
            usage
            exit 1
            ;;
    esac
}

main "$@"