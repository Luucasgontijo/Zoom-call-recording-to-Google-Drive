#!/bin/bash

# Test runner script for the Zoom to Google Drive migration system
# This script runs various types of tests and code quality checks

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Ensure we're in a virtual environment
if [[ -z "$VIRTUAL_ENV" ]]; then
    if [[ -f "venv/bin/activate" ]]; then
        print_status "Activating virtual environment..."
        source venv/bin/activate
    else
        print_error "No virtual environment found. Please run: python -m venv venv && source venv/bin/activate"
        exit 1
    fi
fi

# Install development dependencies if needed
if ! python -c "import pytest" 2>/dev/null; then
    print_status "Installing development dependencies..."
    pip install -r requirements-dev.txt
fi

# Function to run tests
run_tests() {
    print_status "Running unit tests..."
    
    if [[ "$1" == "unit" ]]; then
        python -m pytest tests/test_*.py -v --tb=short
    elif [[ "$1" == "integration" ]]; then
        print_warning "Integration tests require valid API credentials"
        print_warning "Make sure config/.env is properly configured"
        python -m pytest tests/integration/ -v --tb=short
    elif [[ "$1" == "coverage" ]]; then
        python -m pytest tests/test_*.py --cov=src --cov-report=term-missing --cov-report=html:htmlcov
        print_status "Coverage report generated in htmlcov/index.html"
    else
        # Run all unit tests by default
        python -m pytest tests/test_*.py -v --tb=short --cov=src --cov-report=term-missing
    fi
}

# Function to run code quality checks
run_quality_checks() {
    print_status "Running code quality checks..."
    
    # Format code with black
    print_status "Formatting code with black..."
    black src/ tests/ --check --diff
    
    # Sort imports with isort
    print_status "Checking import sorting with isort..."
    isort src/ tests/ --check-only --diff
    
    # Lint with flake8
    print_status "Linting with flake8..."
    flake8 src/ tests/
    
    # Type checking with mypy
    print_status "Type checking with mypy..."
    mypy src/
}

# Function to fix code formatting
fix_formatting() {
    print_status "Fixing code formatting..."
    
    print_status "Running black formatter..."
    black src/ tests/
    
    print_status "Sorting imports with isort..."
    isort src/ tests/
    
    print_status "Code formatting complete!"
}

# Function to run specific test file
run_test_file() {
    if [[ -z "$1" ]]; then
        print_error "Please specify a test file to run"
        exit 1
    fi
    
    print_status "Running test file: $1"
    python -m pytest "$1" -v --tb=short
}

# Function to run tests with specific pattern
run_test_pattern() {
    if [[ -z "$1" ]]; then
        print_error "Please specify a test pattern"
        exit 1
    fi
    
    print_status "Running tests matching pattern: $1"
    python -m pytest -k "$1" -v --tb=short
}

# Function to clean up test artifacts
cleanup() {
    print_status "Cleaning up test artifacts..."
    
    # Remove coverage files
    find . -name ".coverage*" -delete 2>/dev/null || true
    rm -rf htmlcov/ 2>/dev/null || true
    
    # Remove pytest cache
    rm -rf .pytest_cache/ 2>/dev/null || true
    
    # Remove Python cache
    find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find . -name "*.pyc" -delete 2>/dev/null || true
    
    # Remove mypy cache
    rm -rf .mypy_cache/ 2>/dev/null || true
    
    print_status "Cleanup complete!"
}

# Function to show help
show_help() {
    cat << EOF
Usage: $0 [COMMAND] [OPTIONS]

Commands:
    test [unit|integration|coverage]  Run tests (default: unit tests with coverage)
    quality                          Run code quality checks (black, isort, flake8, mypy)
    format                           Fix code formatting with black and isort
    file <test_file>                 Run specific test file
    pattern <pattern>                Run tests matching pattern
    cleanup                          Clean up test artifacts and cache files
    help                             Show this help message

Examples:
    $0 test                          # Run unit tests with coverage
    $0 test unit                     # Run unit tests only
    $0 test integration              # Run integration tests
    $0 test coverage                 # Run tests with detailed coverage report
    $0 quality                       # Run all code quality checks
    $0 format                        # Fix code formatting
    $0 file tests/test_config.py     # Run specific test file
    $0 pattern "test_zoom"           # Run tests with names containing 'test_zoom'
    $0 cleanup                       # Clean up test artifacts

EOF
}

# Parse command line arguments
case "${1:-test}" in
    "test")
        run_tests "${2:-}"
        ;;
    "quality")
        run_quality_checks
        ;;
    "format")
        fix_formatting
        ;;
    "file")
        run_test_file "$2"
        ;;
    "pattern")
        run_test_pattern "$2"
        ;;
    "cleanup")
        cleanup
        ;;
    "help"|"-h"|"--help")
        show_help
        ;;
    *)
        print_error "Unknown command: $1"
        show_help
        exit 1
        ;;
esac

print_status "Done!"