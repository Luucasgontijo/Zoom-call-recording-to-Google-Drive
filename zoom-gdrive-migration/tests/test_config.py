import pytest
import tempfile
import shutil
from unittest.mock import Mock, patch, mock_open
from pathlib import Path

from src.config import Config


class TestConfig:
    """Test configuration management."""
    
    def test_load_from_dict(self):
        """Test loading configuration from dictionary."""
        config_data = {
            'database_url': 'sqlite:///test.db',
            'zoom': {
                'account_id': 'test_account',
                'client_id': 'test_client',
                'client_secret': 'test_secret'
            },
            'gdrive': {
                'credentials_file': '/path/to/creds.json',
                'token_file': '/path/to/token.json',
                'base_folder': 'Test Recordings'
            }
        }
        
        config = Config(config_data)
        
        assert config.database_url == 'sqlite:///test.db'
        assert config.zoom_account_id == 'test_account'
        assert config.zoom_client_id == 'test_client'
        assert config.zoom_client_secret == 'test_secret'
        assert config.gdrive_credentials_file == '/path/to/creds.json'
        assert config.gdrive_token_file == '/path/to/token.json'
        assert config.gdrive_base_folder == 'Test Recordings'
    
    def test_load_from_yaml_file(self):
        """Test loading configuration from YAML file."""
        yaml_content = """
database_url: sqlite:///test.db
zoom:
  account_id: test_account
  client_id: test_client
  client_secret: test_secret
gdrive:
  credentials_file: /path/to/creds.json
  token_file: /path/to/token.json
  base_folder: Test Recordings
        """
        
        with patch('builtins.open', mock_open(read_data=yaml_content)):
            with patch('pathlib.Path.exists', return_value=True):
                config = Config.from_yaml('/path/to/config.yaml')
                
                assert config.database_url == 'sqlite:///test.db'
                assert config.zoom_account_id == 'test_account'
    
    def test_environment_variable_override(self):
        """Test environment variable override."""
        config_data = {
            'database_url': 'sqlite:///test.db',
            'zoom': {
                'account_id': 'test_account'
            }
        }
        
        with patch.dict('os.environ', {'DATABASE_URL': 'sqlite:///override.db'}):
            config = Config(config_data)
            assert config.database_url == 'sqlite:///override.db'
    
    def test_missing_required_config(self):
        """Test error handling for missing required configuration."""
        config_data = {
            'zoom': {
                'account_id': 'test_account'
                # Missing client_id and client_secret
            }
        }
        
        with pytest.raises(ValueError):
            Config(config_data)
    
    def test_default_values(self):
        """Test default configuration values."""
        minimal_config = {
            'database_url': 'sqlite:///test.db',
            'zoom': {
                'account_id': 'test_account',
                'client_id': 'test_client',
                'client_secret': 'test_secret'
            },
            'gdrive': {
                'credentials_file': '/path/to/creds.json'
            }
        }
        
        config = Config(minimal_config)
        
        # Check default values
        assert config.migration_days_to_process == 7
        assert config.migration_batch_size == 10
        assert config.transfer_max_concurrent == 3
        assert config.transfer_max_file_size_gb == 50
        assert config.gdrive_folder_structure == 'date'
        assert config.notifications_enabled is True
    
    def test_property_accessors(self):
        """Test all property accessor methods."""
        config_data = {
            'database_url': 'sqlite:///test.db',
            'zoom': {
                'account_id': 'zoom_account',
                'client_id': 'zoom_client',
                'client_secret': 'zoom_secret'
            },
            'gdrive': {
                'credentials_file': '/creds.json',
                'token_file': '/token.json',
                'base_folder': 'Recordings',
                'folder_structure': 'user'
            },
            'transfer': {
                'rclone_remote': 'gdrive',
                'temp_path': '/tmp',
                'max_concurrent': 5,
                'max_file_size_gb': 10
            },
            'notifications': {
                'enabled': True,
                'slack': {
                    'webhook_url': 'https://hooks.slack.com/test',
                    'enabled': True
                }
            },
            'migration': {
                'days_to_process': 14,
                'batch_size': 20,
                'delete_after_hours': 72
            },
            'logging': {
                'level': 'DEBUG',
                'max_file_size_mb': 50,
                'backup_count': 10
            }
        }
        
        config = Config(config_data)
        
        # Test Zoom properties
        assert config.zoom_account_id == 'zoom_account'
        assert config.zoom_client_id == 'zoom_client'
        assert config.zoom_client_secret == 'zoom_secret'
        
        # Test Google Drive properties
        assert config.gdrive_credentials_file == '/creds.json'
        assert config.gdrive_token_file == '/token.json'
        assert config.gdrive_base_folder == 'Recordings'
        assert config.gdrive_folder_structure == 'user'
        
        # Test transfer properties
        assert config.transfer_rclone_remote == 'gdrive'
        assert config.transfer_temp_path == '/tmp'
        assert config.transfer_max_concurrent == 5
        assert config.transfer_max_file_size_gb == 10
        
        # Test notification properties
        assert config.notifications_enabled is True
        assert config.slack_webhook_url == 'https://hooks.slack.com/test'
        assert config.slack_enabled is True
        
        # Test migration properties
        assert config.migration_days_to_process == 14
        assert config.migration_batch_size == 20
        assert config.migration_delete_after_hours == 72
        
        # Test logging properties
        assert config.logging_level == 'DEBUG'
        assert config.logging_max_file_size_mb == 50
        assert config.logging_backup_count == 10


if __name__ == '__main__':
    pytest.main([__file__])