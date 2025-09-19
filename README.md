# Zoom to Google Drive Migration System

A robust, automated system for migrating Zoom cloud recordings to Google Drive with comprehensive logging, error handling, and monitoring.

## Overview

This system automatically discovers new Zoom recordings, downloads them to a temporary staging area, uploads them to Google Drive with organized folder structure, and cleans up the local files. All operations are logged and monitored with Slack notifications.

## Features

- **Automated Daily Migration**: Scheduled execution via cron or systemd timer
- **Robust Error Handling**: Retry logic, comprehensive logging, and graceful failure recovery
- **Data Integrity**: File verification using checksums and size validation
- **Organized Storage**: Hierarchical folder structure in Google Drive by date and meeting
- **Real-time Monitoring**: Slack notifications for success, failures, and daily summaries
- **Database Tracking**: SQLite database for state management and audit trails
- **Large File Support**: Efficient handling of large video files using rclone
- **API Rate Limiting**: Built-in rate limiting and exponential backoff for API calls

## Architecture

### Core Components

```
zoom-gdrive-migration/
├── src/
│   ├── config.py           # Configuration management
│   ├── database/           # Database models and repositories
│   ├── zoom/              # Zoom API integration
│   ├── gdrive/            # Google Drive API integration
│   ├── transfer/          # File transfer orchestration
│   ├── notifications/     # Slack notification system
│   └── main.py           # Main orchestrator
├── scripts/              # Deployment and maintenance scripts
├── config/              # Configuration files
└── requirements.txt     # Python dependencies
```

### Data Flow

1. **Discovery**: Query Zoom API for new recordings
2. **Download**: Stream recordings to temporary storage
3. **Upload**: Transfer files to Google Drive using rclone
4. **Verify**: Validate file integrity and successful upload
5. **Cleanup**: Remove temporary files and update database
6. **Notify**: Send status notifications via Slack

## Installation

### Prerequisites

- Python 3.9+
- rclone configured with Google Drive
- SQLite
- Valid API credentials for Zoom and Google Drive
- Slack webhook URL (optional)

### Quick Setup

Run the automated setup script on your VPS:

```bash
curl -sSL https://raw.githubusercontent.com/yourusername/zoom-gdrive-migration/main/scripts/setup.sh | sudo bash
```

### Manual Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/yourusername/zoom-gdrive-migration.git
   cd zoom-gdrive-migration
   ```

2. **Install system dependencies**:
   ```bash
   sudo apt update
   sudo apt install -y python3 python3-pip python3-venv sqlite3 rclone
   ```

3. **Create virtual environment**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

4. **Configure rclone for Google Drive**:
   ```bash
   rclone config
   # Follow prompts to set up Google Drive remote named 'gdrive'
   ```

5. **Set up configuration**:
   ```bash
   cp config/config.example.yaml config/config.yaml
   cp config/.env.example config/.env
   # Edit configuration files with your credentials
   ```

6. **Initialize database**:
   ```bash
   python src/main.py --init-db
   ```

## Configuration

### Environment Variables

Create a `.env` file in the config directory:

```bash
# Zoom API Credentials
ZOOM_ACCOUNT_ID=your_zoom_account_id
ZOOM_CLIENT_ID=your_zoom_client_id
ZOOM_CLIENT_SECRET=your_zoom_client_secret

# Google Drive API Credentials
GOOGLE_DRIVE_CREDENTIALS_FILE=path/to/credentials.json
GOOGLE_DRIVE_TOKEN_FILE=path/to/token.json

# Slack Notifications (optional)
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/YOUR/SLACK/WEBHOOK

# Database
DATABASE_URL=sqlite:///var/lib/zoom-migration/zoom_migration.db

# Transfer Settings
RCLONE_REMOTE_NAME=gdrive
TEMP_DOWNLOAD_PATH=/tmp/zoom-downloads
```

### Configuration File

Edit `config/config.yaml`:

```yaml
migration:
  days_to_process: 7
  batch_size: 10
  max_concurrent_downloads: 3
  max_file_size_gb: 50

gdrive:
  base_folder: "Zoom Recordings"
  folder_structure: "date"  # date, user, or meeting

notifications:
  enabled: true
  channels: ["slack"]
  daily_summary: true

logging:
  level: INFO
  max_file_size_mb: 100
  backup_count: 5
```

## Usage

### Manual Execution

Run a migration manually:

```bash
# Run full migration
python src/main.py

# Dry run (no actual transfers)
python src/main.py --dry-run

# Process specific date range
python src/main.py --start-date 2024-01-01 --end-date 2024-01-07

# Initialize database
python src/main.py --init-db

# Test API connections
python src/main.py --test-apis
```

### Automated Execution

The system is designed to run automatically via cron:

```bash
# Daily at 2 AM
0 2 * * * /opt/zoom-gdrive-migration/scripts/run_migration.sh

# With error handling and logging
0 2 * * * /opt/zoom-gdrive-migration/scripts/run_migration.sh 2>&1 | logger -t zoom-migration
```

## Monitoring and Logging

### Log Files

- **Application logs**: `/var/log/zoom-migration/migration.log`
- **Cron logs**: `/var/log/zoom-migration/cron.log`
- **Transfer logs**: Individual log files per migration run

### Database Queries

Check migration status:

```sql
-- Recent migration runs
SELECT * FROM migration_runs ORDER BY start_time DESC LIMIT 10;

-- Failed transfers
SELECT * FROM migration_logs WHERE status = 'error' ORDER BY timestamp DESC;

-- Processing statistics
SELECT 
    DATE(start_time) as date,
    status,
    COUNT(*) as count,
    AVG(total_files) as avg_files,
    AVG(total_size_mb) as avg_size_mb
FROM migration_runs 
GROUP BY DATE(start_time), status;
```

### Slack Notifications

The system sends notifications for:

- **Daily summaries**: Processing statistics and status
- **Error alerts**: Failed transfers, API errors, configuration issues
- **Success confirmations**: Completed migrations with file counts
- **System status**: Service start/stop, configuration changes

## Troubleshooting

### Common Issues

1. **API Authentication Errors**:
   ```bash
   # Test API credentials
   python src/main.py --test-apis
   
   # Check token expiration
   rclone about gdrive:
   ```

2. **File Transfer Failures**:
   ```bash
   # Check rclone configuration
   rclone config show gdrive
   
   # Test transfer manually
   rclone copy /tmp/test.mp4 gdrive:"Zoom Recordings/test/"
   ```

3. **Database Issues**:
   ```bash
   # Check database integrity
   sqlite3 /var/lib/zoom-migration/zoom_migration.db "PRAGMA integrity_check;"
   
   # Reset database (WARNING: deletes all data)
   python src/main.py --init-db --force
   ```

4. **Permission Errors**:
   ```bash
   # Fix ownership
   sudo chown -R zoom-migration:zoom-migration /opt/zoom-gdrive-migration
   sudo chown -R zoom-migration:zoom-migration /var/lib/zoom-migration
   
   # Fix permissions
   chmod 755 /opt/zoom-gdrive-migration/scripts/*.sh
   ```

### Performance Tuning

1. **Increase concurrent downloads** (if bandwidth allows):
   ```yaml
   migration:
     max_concurrent_downloads: 5
   ```

2. **Adjust batch sizes** for large numbers of recordings:
   ```yaml
   migration:
     batch_size: 20
   ```

3. **Configure rclone for better performance**:
   ```bash
   rclone config set gdrive upload_cutoff 200M
   rclone config set gdrive chunk_size 64M
   ```

## Development

### Testing

Run the test suite:

```bash
# Unit tests
python -m pytest tests/unit/

# Integration tests (requires valid API credentials)
python -m pytest tests/integration/

# All tests
python -m pytest
```

### Code Quality

```bash
# Format code
black src/ tests/

# Lint code
flake8 src/ tests/

# Type checking
mypy src/
```

### Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Ensure all tests pass
6. Submit a pull request

## Deployment

### Production Deployment

Use the provided deployment script:

```bash
# Initial deployment
sudo ./scripts/setup.sh

# Updates
./scripts/deploy.sh
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Changelog

### Version 1.0.0 (Initial Release)
- Automated Zoom to Google Drive migration
- Comprehensive error handling and retry logic
- Database tracking and audit trails
- Slack notification integration
- Systemd service configuration
- Production deployment scripts

---

For technical support or feature requests, please open an issue on the project repository.

## Troubleshooting

### Common Issues

1. **rclone not found**: Ensure rclone is installed and in PATH
2. **Google Drive quota exceeded**: Check Drive storage limits
3. **Zoom API rate limits**: System includes automatic retry with backoff
4. **Large file timeouts**: Adjust timeout settings in configuration

### Debug Mode
```bash
python src/main.py --debug --verbose --dry-run
```

### Manual Cleanup
```bash
# Clean temporary files
python src/transfer/cleanup.py

# Reset failed recordings for retry
python src/database/reset_failed.py
```

## Development

### Setup Development Environment
```bash
pip install -r requirements-dev.txt
pre-commit install
```

### Run Tests
```bash
# Unit tests
python -m pytest tests/unit/

# Integration tests (requires API credentials)
python -m pytest tests/integration/

# All tests
python -m pytest
```

### Code Quality
```bash
# Format code
black src/
isort src/

# Lint code
flake8 src/
pylint src/

# Type checking
mypy src/
```

## Security

- All API credentials stored in environment variables
- Service account keys stored securely on VPS
- HTTPS-only communication with all APIs
- Temporary files cleaned up after processing
- Database credentials protected

## Deployment

### VPS Setup
```bash
# Clone repository
git clone <repository-url>
cd zoom-gdrive-migration

# Run setup script
./scripts/setup.sh

# Configure systemd service
sudo systemctl enable zoom-migration
sudo systemctl start zoom-migration
```

### Updates
```bash
# Pull latest changes
git pull origin main

# Restart service
sudo systemctl restart zoom-migration
```

## Support

For issues and questions:
1. Check logs in `logs/` directory
2. Review Slack notifications for error context
3. Query database for migration status
4. Consult troubleshooting section above

## License

MIT License - see LICENSE file for details.