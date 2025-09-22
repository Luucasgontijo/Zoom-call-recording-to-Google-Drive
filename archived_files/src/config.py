"""Configuration management for Zoom to Google Drive migration."""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from dotenv import load_dotenv
from pydantic_settings import BaseSettings
from pydantic import Field


class MigrationSettings(BaseSettings):
    """Migration-specific settings."""
    
    recording_age_days: int = Field(default=19, description="Age in days after which recordings are migrated")
    deletion_delay_minutes: int = Field(default=60, description="Delay before deleting from Zoom after successful upload")
    max_file_size_gb: int = Field(default=5, description="Maximum file size in GB")
    retry_attempts: int = Field(default=3, description="Number of retry attempts for failed operations")
    retry_delay_minutes: int = Field(default=5, description="Delay between retry attempts")
    batch_size: int = Field(default=10, description="Number of recordings to process in a batch")
    max_concurrent_downloads: int = Field(default=3, description="Maximum concurrent download operations")


class GoogleDriveSettings(BaseSettings):
    """Google Drive-specific settings."""
    
    parent_folder_name: str = Field(default="Zoom Recordings", description="Parent folder name in Google Drive")
    folder_name_pattern: str = Field(default="{topic} - {start_time} - {meeting_id}", description="Meeting folder naming pattern")
    file_name_pattern: str = Field(default="{topic} - {start_time} - {file_type} - {meeting_id}", description="File naming pattern")


class ZoomSettings(BaseSettings):
    """Zoom API settings."""
    
    api_timeout_seconds: int = Field(default=30, description="API request timeout")
    download_timeout_seconds: int = Field(default=3600, description="Download timeout")
    enable_public_access_temporarily: bool = Field(default=True, description="Temporarily enable public access for downloads")


class RcloneSettings(BaseSettings):
    """rclone configuration settings."""
    
    config_file: str = Field(default="~/.config/rclone/rclone.conf", description="rclone config file path")
    transfer_timeout_seconds: int = Field(default=7200, description="Transfer timeout")
    retry_attempts: int = Field(default=3, description="Number of retry attempts")
    bandwidth_limit: str = Field(default="0", description="Bandwidth limit (0 = no limit)")
    check_first: bool = Field(default=True, description="Check file before transfer")
    copy_links: bool = Field(default=True, description="Copy symbolic links as files")


class NotificationSettings(BaseSettings):
    """Notification settings."""
    
    slack_enabled: bool = Field(default=True, description="Enable Slack notifications")
    email_enabled: bool = Field(default=False, description="Enable email notifications")
    notify_on_success: bool = Field(default=False, description="Notify on successful migrations")
    notify_on_failure: bool = Field(default=True, description="Notify on failed migrations")
    notify_on_start: bool = Field(default=True, description="Notify when migration starts")
    notify_daily_summary: bool = Field(default=True, description="Send daily summary")


class LoggingSettings(BaseSettings):
    """Logging configuration."""
    
    level: str = Field(default="INFO", description="Log level")
    format: str = Field(default="%(asctime)s - %(name)s - %(levelname)s - %(message)s", description="Log format")
    max_file_size_mb: int = Field(default=100, description="Maximum log file size in MB")
    backup_count: int = Field(default=7, description="Number of backup log files")
    console_output: bool = Field(default=True, description="Enable console output")


class DatabaseSettings(BaseSettings):
    """Database configuration."""
    
    connection_pool_size: int = Field(default=5, description="Connection pool size")
    max_overflow: int = Field(default=10, description="Maximum overflow connections")
    pool_timeout: int = Field(default=30, description="Pool timeout in seconds")


class Config:
    """Main configuration class."""
    
    def __init__(self, config_dir: Optional[Path] = None):
        """Initialize configuration."""
        self.config_dir = config_dir or Path(__file__).parent.parent / "config"
        self._load_environment()
        self._load_yaml_config()
    
    def _load_environment(self):
        """Load environment variables."""
        env_file = self.config_dir / ".env"
        if env_file.exists():
            load_dotenv(env_file)
    
    def _load_yaml_config(self):
        """Load YAML configuration."""
        yaml_file = self.config_dir / "settings.yaml"
        if yaml_file.exists():
            with open(yaml_file, 'r') as f:
                yaml_config = yaml.safe_load(f)
            
            self.migration = MigrationSettings(**yaml_config.get('migration', {}))
            self.google_drive = GoogleDriveSettings(**yaml_config.get('google_drive', {}))
            self.zoom = ZoomSettings(**yaml_config.get('zoom', {}))
            self.rclone = RcloneSettings(**yaml_config.get('rclone', {}))
            self.notifications = NotificationSettings(**yaml_config.get('notifications', {}))
            self.logging = LoggingSettings(**yaml_config.get('logging', {}))
            self.database = DatabaseSettings(**yaml_config.get('database', {}))
        else:
            # Use defaults if no YAML config
            self.migration = MigrationSettings()
            self.google_drive = GoogleDriveSettings()
            self.zoom = ZoomSettings()
            self.rclone = RcloneSettings()
            self.notifications = NotificationSettings()
            self.logging = LoggingSettings()
            self.database = DatabaseSettings()
    
    @property
    def zoom_account_id(self) -> str:
        """Get Zoom account ID."""
        return os.getenv('ZOOM_ACCOUNT_ID', '')
    
    @property
    def zoom_client_id(self) -> str:
        """Get Zoom client ID."""
        return os.getenv('ZOOM_CLIENT_ID', '')
    
    @property
    def zoom_client_secret(self) -> str:
        """Get Zoom client secret."""
        return os.getenv('ZOOM_CLIENT_SECRET', '')
    
    @property
    def google_drive_credentials_file(self) -> Path:
        """Get Google Drive OAuth credentials file path."""
        # Try OAuth credentials first, fall back to service account
        oauth_path = os.getenv('GOOGLE_DRIVE_OAUTH_CREDENTIALS_FILE')
        service_path = os.getenv('GOOGLE_DRIVE_CREDENTIALS_FILE', 'config/credentials.json')
        
        path = oauth_path or service_path
        return Path(path) if path.startswith('/') else self.config_dir.parent / path
    
    @property
    def google_drive_token_file(self) -> Path:
        """Get Google Drive token file path."""
        # Use drive_token.json for OAuth tokens, token.json for legacy
        default_token = 'config/drive_token.json' if os.getenv('GOOGLE_DRIVE_OAUTH_CREDENTIALS_FILE') else 'config/token.json'
        path = os.getenv('GOOGLE_DRIVE_TOKEN_FILE', default_token)
        return Path(path) if path.startswith('/') else self.config_dir.parent / path
    
    @property
    def slack_webhook_url(self) -> str:
        """Get Slack webhook URL."""
        return os.getenv('SLACK_WEBHOOK_URL', '')
    
    @property
    def slack_channel(self) -> str:
        """Get Slack channel."""
        return os.getenv('SLACK_CHANNEL', '#zoom-migration')
    
    @property
    def database_url(self) -> str:
        """Get database URL."""
        return os.getenv('DATABASE_URL', 'sqlite:///zoom_migration.db')
    
    @property
    def temp_download_path(self) -> Path:
        """Get temporary download path."""
        path = os.getenv('TEMP_DOWNLOAD_PATH', './temp')
        return Path(path) if path.startswith('/') else self.config_dir.parent / path
    
    @property
    def rclone_remote_name(self) -> str:
        """Get rclone remote name."""
        return os.getenv('RCLONE_REMOTE_NAME', 'gdrive')
    
    @property
    def log_level(self) -> str:
        """Get log level."""
        return os.getenv('LOG_LEVEL', self.logging.level)
    
    def validate(self) -> Dict[str, Any]:
        """Validate configuration and return any issues."""
        issues = {}
        
        # Check required environment variables
        required_env_vars = [
            'ZOOM_ACCOUNT_ID',
            'ZOOM_CLIENT_ID', 
            'ZOOM_CLIENT_SECRET',
            'SLACK_WEBHOOK_URL'
        ]
        
        missing_env = [var for var in required_env_vars if not os.getenv(var)]
        if missing_env:
            issues['missing_environment_variables'] = missing_env
        
        # Check file paths
        if not self.google_drive_credentials_file.exists():
            issues['missing_google_credentials'] = str(self.google_drive_credentials_file)
        
        # Check temp directory
        if not self.temp_download_path.exists():
            try:
                self.temp_download_path.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                issues['temp_directory_creation_failed'] = str(e)
        
        return issues


# Global configuration instance
config = Config()