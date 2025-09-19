import pytest
import os
import tempfile
import shutil
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from src.config import Config
from src.database.models import Recording, RecordingFile, ZoomUser, MigrationRun
from src.database.repository import DatabaseRepository
from src.zoom.api_client import ZoomAPIClient
from src.gdrive.api_client import GoogleDriveClient
from src.transfer.manager import FileTransferManager
from src.notifications.manager import NotificationManager
from src.main import MigrationOrchestrator


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    temp_dir = tempfile.mkdtemp()
    yield temp_dir
    shutil.rmtree(temp_dir)


@pytest.fixture
def test_config(temp_dir):
    """Create a test configuration."""
    config_data = {
        'database_url': f'sqlite:///{temp_dir}/test.db',
        'zoom': {
            'account_id': 'test_account',
            'client_id': 'test_client',
            'client_secret': 'test_secret'
        },
        'gdrive': {
            'credentials_file': f'{temp_dir}/credentials.json',
            'token_file': f'{temp_dir}/token.json',
            'base_folder': 'Test Recordings',
            'folder_structure': 'date'
        },
        'transfer': {
            'rclone_remote': 'test_gdrive',
            'temp_path': temp_dir,
            'max_concurrent': 2,
            'max_file_size_gb': 5
        },
        'notifications': {
            'slack': {
                'webhook_url': 'https://hooks.slack.com/test',
                'enabled': True
            }
        },
        'migration': {
            'days_to_process': 7,
            'batch_size': 10,
            'delete_after_hours': 168
        }
    }
    
    # Create mock credentials file
    credentials_file = Path(temp_dir) / 'credentials.json'
    credentials_file.write_text('{"test": "credentials"}')
    
    return Config(config_data)


@pytest.fixture
def mock_db_repo():
    """Create a mock database repository."""
    repo = Mock(spec=DatabaseRepository)
    repo.create_tables = Mock()
    repo.get_users = Mock(return_value=[])
    repo.save_recording = Mock()
    repo.save_recording_file = Mock()
    repo.get_recording_by_uuid = Mock(return_value=None)
    repo.start_migration_run = Mock(return_value=1)
    repo.complete_migration_run = Mock()
    repo.log_migration_event = Mock()
    return repo


@pytest.fixture
def mock_zoom_client():
    """Create a mock Zoom API client."""
    client = Mock(spec=ZoomAPIClient)
    client.get_users = Mock(return_value=[])
    client.get_user_recordings = Mock(return_value=[])
    client.delete_recording = Mock(return_value=True)
    return client


@pytest.fixture
def mock_gdrive_client():
    """Create a mock Google Drive client."""
    client = Mock(spec=GoogleDriveClient)
    client.create_folder = Mock(return_value='folder_id')
    client.get_folder_id = Mock(return_value='folder_id')
    client.file_exists = Mock(return_value=False)
    client.verify_file = Mock(return_value=True)
    return client


@pytest.fixture
def mock_transfer_manager():
    """Create a mock file transfer manager."""
    manager = Mock(spec=FileTransferManager)
    manager.download_file = Mock(return_value='/tmp/test_file.mp4')
    manager.upload_file = Mock(return_value=True)
    manager.verify_upload = Mock(return_value=True)
    manager.cleanup_file = Mock()
    return manager


@pytest.fixture
def mock_notification_manager():
    """Create a mock notification manager."""
    manager = Mock(spec=NotificationManager)
    manager.send_migration_start = Mock()
    manager.send_migration_complete = Mock()
    manager.send_error_alert = Mock()
    manager.send_daily_summary = Mock()
    return manager


class TestMigrationOrchestrator:
    """Test the main migration orchestrator."""
    
    def test_init(self, test_config):
        """Test orchestrator initialization."""
        with patch('src.main.DatabaseRepository'), \
             patch('src.main.ZoomAPIClient'), \
             patch('src.main.GoogleDriveClient'), \
             patch('src.main.FileTransferManager'), \
             patch('src.main.NotificationManager'):
            
            orchestrator = MigrationOrchestrator(test_config)
            assert orchestrator.config == test_config
            assert orchestrator.db_repo is not None
            assert orchestrator.zoom_client is not None
            assert orchestrator.gdrive_client is not None
            assert orchestrator.transfer_manager is not None
            assert orchestrator.notification_manager is not None
    
    def test_discover_recordings(self, test_config, mock_db_repo, mock_zoom_client):
        """Test recording discovery."""
        # Mock data
        mock_user = ZoomUser(
            user_id='user123',
            email='test@example.com',
            display_name='Test User'
        )
        
        mock_recording_data = {
            'uuid': 'rec123',
            'meeting_id': 'meet123',
            'topic': 'Test Meeting',
            'start_time': '2024-01-01T10:00:00Z',
            'duration': 3600,
            'host_id': 'user123',
            'recording_files': [
                {
                    'id': 'file123',
                    'meeting_id': 'meet123',
                    'recording_start': '2024-01-01T10:00:00Z',
                    'recording_end': '2024-01-01T11:00:00Z',
                    'file_type': 'MP4',
                    'file_size': 1024000,
                    'download_url': 'https://example.com/download'
                }
            ]
        }
        
        mock_zoom_client.get_users.return_value = [mock_user]
        mock_zoom_client.get_user_recordings.return_value = [mock_recording_data]
        
        with patch('src.main.DatabaseRepository', return_value=mock_db_repo), \
             patch('src.main.ZoomAPIClient', return_value=mock_zoom_client), \
             patch('src.main.GoogleDriveClient'), \
             patch('src.main.FileTransferManager'), \
             patch('src.main.NotificationManager'):
            
            orchestrator = MigrationOrchestrator(test_config)
            recordings = orchestrator._discover_recordings()
            
            assert len(recordings) == 1
            assert recordings[0]['uuid'] == 'rec123'
            assert len(recordings[0]['recording_files']) == 1
    
    def test_process_recording(self, test_config, mock_db_repo, mock_zoom_client, 
                              mock_gdrive_client, mock_transfer_manager, 
                              mock_notification_manager):
        """Test processing a single recording."""
        recording_data = {
            'uuid': 'rec123',
            'meeting_id': 'meet123',
            'topic': 'Test Meeting',
            'start_time': '2024-01-01T10:00:00Z',
            'duration': 3600,
            'host_id': 'user123',
            'recording_files': [
                {
                    'id': 'file123',
                    'meeting_id': 'meet123',
                    'recording_start': '2024-01-01T10:00:00Z',
                    'recording_end': '2024-01-01T11:00:00Z',
                    'file_type': 'MP4',
                    'file_size': 1024000,
                    'download_url': 'https://example.com/download'
                }
            ]
        }
        
        with patch('src.main.DatabaseRepository', return_value=mock_db_repo), \
             patch('src.main.ZoomAPIClient', return_value=mock_zoom_client), \
             patch('src.main.GoogleDriveClient', return_value=mock_gdrive_client), \
             patch('src.main.FileTransferManager', return_value=mock_transfer_manager), \
             patch('src.main.NotificationManager', return_value=mock_notification_manager):
            
            orchestrator = MigrationOrchestrator(test_config)
            success = orchestrator._process_recording(recording_data, 1)
            
            assert success is True
            mock_transfer_manager.download_file.assert_called_once()
            mock_transfer_manager.upload_file.assert_called_once()
            mock_transfer_manager.verify_upload.assert_called_once()
            mock_db_repo.save_recording.assert_called_once()
            mock_db_repo.save_recording_file.assert_called_once()
    
    def test_cleanup_old_recordings(self, test_config, mock_db_repo, mock_zoom_client):
        """Test cleanup of old recordings."""
        mock_recording = Recording(
            uuid='rec123',
            meeting_id='meet123',
            topic='Old Meeting',
            start_time='2024-01-01T10:00:00Z',
            migrated_at='2024-01-01T12:00:00Z',
            status='completed'
        )
        
        mock_db_repo.get_old_completed_recordings.return_value = [mock_recording]
        mock_zoom_client.delete_recording.return_value = True
        
        with patch('src.main.DatabaseRepository', return_value=mock_db_repo), \
             patch('src.main.ZoomAPIClient', return_value=mock_zoom_client), \
             patch('src.main.GoogleDriveClient'), \
             patch('src.main.FileTransferManager'), \
             patch('src.main.NotificationManager'):
            
            orchestrator = MigrationOrchestrator(test_config)
            deleted_count = orchestrator._cleanup_old_recordings()
            
            assert deleted_count == 1
            mock_zoom_client.delete_recording.assert_called_once_with('meet123', 'rec123')
    
    def test_run_migration_success(self, test_config, mock_db_repo, mock_zoom_client,
                                  mock_gdrive_client, mock_transfer_manager,
                                  mock_notification_manager):
        """Test successful migration run."""
        # Mock data
        mock_user = ZoomUser(
            user_id='user123',
            email='test@example.com',
            display_name='Test User'
        )
        
        mock_recording_data = {
            'uuid': 'rec123',
            'meeting_id': 'meet123',
            'topic': 'Test Meeting',
            'start_time': '2024-01-01T10:00:00Z',
            'duration': 3600,
            'host_id': 'user123',
            'recording_files': [
                {
                    'id': 'file123',
                    'meeting_id': 'meet123',
                    'recording_start': '2024-01-01T10:00:00Z',
                    'recording_end': '2024-01-01T11:00:00Z',
                    'file_type': 'MP4',
                    'file_size': 1024000,
                    'download_url': 'https://example.com/download'
                }
            ]
        }
        
        mock_zoom_client.get_users.return_value = [mock_user]
        mock_zoom_client.get_user_recordings.return_value = [mock_recording_data]
        mock_db_repo.start_migration_run.return_value = 1
        
        with patch('src.main.DatabaseRepository', return_value=mock_db_repo), \
             patch('src.main.ZoomAPIClient', return_value=mock_zoom_client), \
             patch('src.main.GoogleDriveClient', return_value=mock_gdrive_client), \
             patch('src.main.FileTransferManager', return_value=mock_transfer_manager), \
             patch('src.main.NotificationManager', return_value=mock_notification_manager):
            
            orchestrator = MigrationOrchestrator(test_config)
            result = orchestrator.run_migration()
            
            assert result['success'] is True
            assert result['processed_recordings'] == 1
            assert result['failed_recordings'] == 0
            
            mock_notification_manager.send_migration_start.assert_called_once()
            mock_notification_manager.send_migration_complete.assert_called_once()
            mock_db_repo.complete_migration_run.assert_called_once()
    
    def test_run_migration_with_errors(self, test_config, mock_db_repo, 
                                      mock_zoom_client, mock_gdrive_client,
                                      mock_transfer_manager, mock_notification_manager):
        """Test migration run with errors."""
        # Mock transfer failure
        mock_transfer_manager.download_file.side_effect = Exception("Download failed")
        
        mock_user = ZoomUser(
            user_id='user123',
            email='test@example.com',
            display_name='Test User'
        )
        
        mock_recording_data = {
            'uuid': 'rec123',
            'meeting_id': 'meet123',
            'topic': 'Test Meeting',
            'start_time': '2024-01-01T10:00:00Z',
            'duration': 3600,
            'host_id': 'user123',
            'recording_files': [
                {
                    'id': 'file123',
                    'meeting_id': 'meet123',
                    'recording_start': '2024-01-01T10:00:00Z',
                    'recording_end': '2024-01-01T11:00:00Z',
                    'file_type': 'MP4',
                    'file_size': 1024000,
                    'download_url': 'https://example.com/download'
                }
            ]
        }
        
        mock_zoom_client.get_users.return_value = [mock_user]
        mock_zoom_client.get_user_recordings.return_value = [mock_recording_data]
        mock_db_repo.start_migration_run.return_value = 1
        
        with patch('src.main.DatabaseRepository', return_value=mock_db_repo), \
             patch('src.main.ZoomAPIClient', return_value=mock_zoom_client), \
             patch('src.main.GoogleDriveClient', return_value=mock_gdrive_client), \
             patch('src.main.FileTransferManager', return_value=mock_transfer_manager), \
             patch('src.main.NotificationManager', return_value=mock_notification_manager):
            
            orchestrator = MigrationOrchestrator(test_config)
            result = orchestrator.run_migration()
            
            assert result['success'] is True  # Overall success even with individual failures
            assert result['processed_recordings'] == 0
            assert result['failed_recordings'] == 1
            
            mock_notification_manager.send_error_alert.assert_called()
    
    def test_dry_run_mode(self, test_config, mock_db_repo, mock_zoom_client,
                         mock_gdrive_client, mock_transfer_manager,
                         mock_notification_manager):
        """Test dry run mode doesn't perform actual operations."""
        mock_user = ZoomUser(
            user_id='user123',
            email='test@example.com',
            display_name='Test User'
        )
        
        mock_recording_data = {
            'uuid': 'rec123',
            'meeting_id': 'meet123',
            'topic': 'Test Meeting',
            'start_time': '2024-01-01T10:00:00Z',
            'duration': 3600,
            'host_id': 'user123',
            'recording_files': [
                {
                    'id': 'file123',
                    'meeting_id': 'meet123',
                    'recording_start': '2024-01-01T10:00:00Z',
                    'recording_end': '2024-01-01T11:00:00Z',
                    'file_type': 'MP4',
                    'file_size': 1024000,
                    'download_url': 'https://example.com/download'
                }
            ]
        }
        
        mock_zoom_client.get_users.return_value = [mock_user]
        mock_zoom_client.get_user_recordings.return_value = [mock_recording_data]
        
        with patch('src.main.DatabaseRepository', return_value=mock_db_repo), \
             patch('src.main.ZoomAPIClient', return_value=mock_zoom_client), \
             patch('src.main.GoogleDriveClient', return_value=mock_gdrive_client), \
             patch('src.main.FileTransferManager', return_value=mock_transfer_manager), \
             patch('src.main.NotificationManager', return_value=mock_notification_manager):
            
            orchestrator = MigrationOrchestrator(test_config)
            result = orchestrator.run_migration(dry_run=True)
            
            assert result['dry_run'] is True
            assert result['would_process'] == 1
            
            # Verify no actual operations were performed
            mock_transfer_manager.download_file.assert_not_called()
            mock_transfer_manager.upload_file.assert_not_called()
            mock_db_repo.save_recording.assert_not_called()
            mock_zoom_client.delete_recording.assert_not_called()


if __name__ == '__main__':
    pytest.main([__file__])