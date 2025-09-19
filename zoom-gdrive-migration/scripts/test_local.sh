#!/bin/bash

# Local testing script for Zoom to Google Drive migration
# This script sets up a safe testing environment and runs tests without any destructive operations

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_header() {
    echo -e "\n${BLUE}=================================${NC}"
    echo -e "${BLUE} $1${NC}"
    echo -e "${BLUE}=================================${NC}\n"
}

print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_step() {
    echo -e "\n${YELLOW}→${NC} $1"
}

# Function to check prerequisites
check_prerequisites() {
    print_header "Checking Prerequisites"
    
    # Check Python version
    if command -v python3 >/dev/null 2>&1; then
        PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2)
        print_status "Python version: $PYTHON_VERSION"
    else
        print_error "Python 3 not found. Please install Python 3.9 or higher."
        exit 1
    fi
    
    # Check if virtual environment exists
    if [[ ! -d "venv" ]]; then
        print_warning "Virtual environment not found. Creating one..."
        python3 -m venv venv
    fi
    
    # Activate virtual environment
    if [[ -z "$VIRTUAL_ENV" ]]; then
        print_status "Activating virtual environment..."
        source venv/bin/activate
    fi
    
    # Install requirements if needed
    if ! pip show requests >/dev/null 2>&1; then
        print_status "Installing requirements..."
        pip install -r requirements.txt
    fi
    
    print_status "Prerequisites check complete!"
}

# Function to set up test configuration
setup_test_config() {
    print_header "Setting Up Test Configuration"
    
    # Create necessary directories
    print_step "Creating test directories..."
    mkdir -p data logs temp config
    
    # Copy example config if .env doesn't exist
    if [[ ! -f "config/.env" ]]; then
        print_step "Creating .env from example..."
        cp config/.env.example config/.env
        print_warning "Please edit config/.env with your API credentials before running tests"
        print_warning "The system is configured for safe testing by default"
    else
        print_status "Found existing .env file"
    fi
    
    # Set test environment variables
    export CONFIG_FILE="config/config.test.yaml"
    export DRY_RUN_MODE=true
    export DISABLE_FILE_OPERATIONS=true
    export DISABLE_ZOOM_DELETION=true
    
    print_status "Test configuration complete!"
}

# Function to validate configuration
validate_config() {
    print_header "Validating Configuration"
    
    print_step "Testing configuration loading..."
    if python3 -c "
import sys
sys.path.append('src')
from config import Config
try:
    config = Config.from_yaml('config/config.test.yaml')
    print('✓ Configuration loaded successfully')
except Exception as e:
    print(f'✗ Configuration error: {e}')
    sys.exit(1)
"; then
        print_status "Configuration validation passed!"
    else
        print_error "Configuration validation failed!"
        exit 1
    fi
}

# Function to test database setup
test_database() {
    print_header "Testing Database Setup"
    
    print_step "Initializing test database..."
    if python3 src/main.py --init-db --config config/config.test.yaml; then
        print_status "Database initialization successful!"
    else
        print_error "Database initialization failed!"
        exit 1
    fi
    
    print_step "Testing database connectivity..."
    if python3 -c "
import sys
sys.path.append('src')
from database.repository import DatabaseRepository
try:
    repo = DatabaseRepository('sqlite:///data/zoom_migration.db')
    repo.create_tables()
    print('✓ Database connectivity test passed')
except Exception as e:
    print(f'✗ Database test failed: {e}')
    sys.exit(1)
"; then
        print_status "Database tests passed!"
    else
        print_error "Database tests failed!"
        exit 1
    fi
}

# Function to test API connections (without credentials)
test_api_structure() {
    print_header "Testing API Client Structure"
    
    print_step "Testing Zoom API client structure..."
    if python3 -c "
import sys
sys.path.append('src')
try:
    from zoom.api_client import ZoomAPIClient
    # Test with dummy credentials - won't connect but validates structure
    client = ZoomAPIClient({
        'account_id': 'test',
        'client_id': 'test', 
        'client_secret': 'test'
    })
    print('✓ Zoom API client structure OK')
except Exception as e:
    print(f'✗ Zoom API client error: {e}')
    sys.exit(1)
"; then
        print_status "Zoom API client structure test passed!"
    else
        print_error "Zoom API client structure test failed!"
        exit 1
    fi
    
    print_step "Testing Google Drive API client structure..."
    if python3 -c "
import sys
sys.path.append('src')
try:
    from gdrive.api_client import GoogleDriveClient
    # Test structure without credentials
    print('✓ Google Drive API client structure OK')
except Exception as e:
    print(f'✗ Google Drive API client error: {e}')
    sys.exit(1)
"; then
        print_status "Google Drive API client structure test passed!"
    else
        print_error "Google Drive API client structure test failed!"
        exit 1
    fi
}

# Function to run dry-run test
run_dry_run_test() {
    print_header "Running Dry-Run Migration Test"
    
    print_warning "This test will attempt to connect to APIs if credentials are provided"
    print_warning "No files will be downloaded, uploaded, or deleted"
    
    print_step "Running migration in dry-run mode..."
    if python3 src/main.py --dry-run --config config/config.test.yaml; then
        print_status "Dry-run migration test completed successfully!"
    else
        print_warning "Dry-run test failed - this might be due to missing API credentials"
        print_status "You can configure credentials in config/.env to test API connectivity"
    fi
}

# Function to run unit tests
run_unit_tests() {
    print_header "Running Unit Tests"
    
    if command -v pytest >/dev/null 2>&1; then
        print_step "Running unit tests..."
        if pytest tests/test_*.py -v; then
            print_status "Unit tests passed!"
        else
            print_error "Some unit tests failed!"
            exit 1
        fi
    else
        print_warning "pytest not found. Installing..."
        pip install pytest
        pytest tests/test_*.py -v
    fi
}

# Function to show next steps
show_next_steps() {
    print_header "Next Steps"
    
    echo -e "${GREEN}Your local test environment is ready!${NC}\n"
    
    echo -e "${YELLOW}To test with real API credentials:${NC}"
    echo -e "1. Edit ${BLUE}config/.env${NC} with your API credentials"
    echo -e "2. Run: ${BLUE}python3 src/main.py --test-apis${NC}"
    echo -e "3. Run: ${BLUE}python3 src/main.py --dry-run${NC}\n"
    
    echo -e "${YELLOW}Available test commands:${NC}"
    echo -e "• ${BLUE}python3 src/main.py --help${NC} - Show all options"
    echo -e "• ${BLUE}python3 src/main.py --init-db${NC} - Initialize database"
    echo -e "• ${BLUE}python3 src/main.py --test-apis${NC} - Test API connectivity"
    echo -e "• ${BLUE}python3 src/main.py --dry-run${NC} - Run migration simulation"
    echo -e "• ${BLUE}./scripts/test.sh${NC} - Run unit tests and code quality checks\n"
    
    echo -e "${YELLOW}Safety features enabled:${NC}"
    echo -e "• All operations run in dry-run mode by default"
    echo -e "• No files will be downloaded or uploaded"
    echo -e "• No Zoom recordings will be deleted"
    echo -e "• Test database and folders are isolated\n"
    
    echo -e "${GREEN}Happy testing! 🚀${NC}"
}

# Main execution
main() {
    print_header "Zoom to Google Drive Migration - Local Testing Setup"
    
    check_prerequisites
    setup_test_config
    validate_config
    test_database
    test_api_structure
    run_unit_tests
    run_dry_run_test
    show_next_steps
}

# Check command line arguments
case "${1:-setup}" in
    "setup")
        main
        ;;
    "config")
        setup_test_config
        ;;
    "db")
        test_database
        ;;
    "api")
        test_api_structure
        ;;
    "dry-run")
        run_dry_run_test
        ;;
    "tests")
        run_unit_tests
        ;;
    "help"|"-h"|"--help")
        echo "Usage: $0 [setup|config|db|api|dry-run|tests|help]"
        echo ""
        echo "Commands:"
        echo "  setup    - Run complete test environment setup (default)"
        echo "  config   - Set up test configuration only"
        echo "  db       - Test database setup only"
        echo "  api      - Test API client structure only"
        echo "  dry-run  - Run dry-run migration test"
        echo "  tests    - Run unit tests only"
        echo "  help     - Show this help message"
        ;;
    *)
        print_error "Unknown command: $1"
        echo "Use '$0 help' for available commands"
        exit 1
        ;;
esac