import pytest
from unittest.mock import Mock, patch, MagicMock
import requests
from datetime import datetime, timedelta

from src.zoom.api_client import ZoomAPIClient
from src.zoom.recording_manager import ZoomRecordingManager


class TestZoomAPIClient:
    """Test Zoom API client functionality."""
    
    @pytest.fixture
    def zoom_client(self):
        """Create a test Zoom API client."""
        config = {
            'account_id': 'test_account',
            'client_id': 'test_client',
            'client_secret': 'test_secret'
        }
        return ZoomAPIClient(config)
    
    def test_init(self, zoom_client):
        """Test client initialization."""
        assert zoom_client.account_id == 'test_account'
        assert zoom_client.client_id == 'test_client'
        assert zoom_client.client_secret == 'test_secret'
        assert zoom_client.base_url == 'https://api.zoom.us/v2'
    
    @patch('src.zoom.api_client.requests.post')
    def test_get_access_token(self, mock_post, zoom_client):
        """Test OAuth token generation."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'access_token': 'test_token',
            'token_type': 'Bearer',
            'expires_in': 3600
        }
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response
        
        token = zoom_client._get_access_token()
        
        assert token == 'test_token'
        mock_post.assert_called_once()
        
        # Verify the token is cached
        cached_token = zoom_client._get_access_token()
        assert cached_token == 'test_token'
        # Should still only be called once due to caching
        assert mock_post.call_count == 1
    
    @patch('src.zoom.api_client.requests.get')
    def test_get_users(self, mock_get, zoom_client):
        """Test getting list of users."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'users': [
                {
                    'id': 'user1',
                    'email': 'user1@example.com',
                    'display_name': 'User One',
                    'dept': 'Engineering'
                },
                {
                    'id': 'user2', 
                    'email': 'user2@example.com',
                    'display_name': 'User Two',
                    'dept': 'Marketing'
                }
            ],
            'page_count': 1,
            'page_size': 30,
            'total_records': 2
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        with patch.object(zoom_client, '_get_access_token', return_value='test_token'):
            users = zoom_client.get_users()
        
        assert len(users) == 2
        assert users[0]['id'] == 'user1'
        assert users[1]['email'] == 'user2@example.com'
    
    @patch('src.zoom.api_client.requests.get')
    def test_get_user_recordings(self, mock_get, zoom_client):
        """Test getting user recordings."""
        mock_response = Mock()
        mock_response.json.return_value = {
            'meetings': [
                {
                    'uuid': 'rec123',
                    'id': 'meet123',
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
            ],
            'page_count': 1,
            'page_size': 30,
            'total_records': 1
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        with patch.object(zoom_client, '_get_access_token', return_value='test_token'):
            recordings = zoom_client.get_user_recordings('user123')
        
        assert len(recordings) == 1
        assert recordings[0]['uuid'] == 'rec123'
        assert recordings[0]['topic'] == 'Test Meeting'
        assert len(recordings[0]['recording_files']) == 1
    
    @patch('src.zoom.api_client.requests.delete')
    def test_delete_recording(self, mock_delete, zoom_client):
        """Test deleting a recording."""
        mock_response = Mock()
        mock_response.status_code = 204
        mock_response.raise_for_status.return_value = None
        mock_delete.return_value = mock_response
        
        with patch.object(zoom_client, '_get_access_token', return_value='test_token'):
            result = zoom_client.delete_recording('meet123', 'rec123')
        
        assert result is True
        mock_delete.assert_called_once()
    
    @patch('src.zoom.api_client.requests.get')
    def test_api_error_handling(self, mock_get, zoom_client):
        """Test API error handling."""
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError('API Error')
        mock_get.return_value = mock_response
        
        with patch.object(zoom_client, '_get_access_token', return_value='test_token'):
            with pytest.raises(requests.exceptions.HTTPError):
                zoom_client.get_users()
    
    @patch('src.zoom.api_client.requests.get')
    def test_rate_limiting(self, mock_get, zoom_client):
        """Test rate limiting handling."""
        # First call returns rate limit error
        rate_limit_response = Mock()
        rate_limit_response.status_code = 429
        rate_limit_response.headers = {'Retry-After': '1'}
        rate_limit_response.raise_for_status.side_effect = requests.exceptions.HTTPError('Rate Limited')
        
        # Second call succeeds
        success_response = Mock()
        success_response.json.return_value = {'users': []}
        success_response.raise_for_status.return_value = None
        
        mock_get.side_effect = [rate_limit_response, success_response]
        
        with patch.object(zoom_client, '_get_access_token', return_value='test_token'):
            with patch('time.sleep'):  # Mock sleep to speed up test
                users = zoom_client.get_users()
        
        assert users == []
        assert mock_get.call_count == 2


class TestZoomRecordingManager:
    """Test Zoom recording manager functionality."""
    
    @pytest.fixture
    def mock_api_client(self):
        """Create a mock Zoom API client."""
        client = Mock(spec=ZoomAPIClient)
        return client
    
    @pytest.fixture
    def mock_db_repo(self):
        """Create a mock database repository."""
        from src.database.repository import DatabaseRepository
        repo = Mock(spec=DatabaseRepository)
        return repo
    
    @pytest.fixture
    def recording_manager(self, mock_api_client, mock_db_repo):
        """Create a recording manager with mocked dependencies."""
        return ZoomRecordingManager(mock_api_client, mock_db_repo)
    
    def test_discover_new_recordings(self, recording_manager, mock_api_client, mock_db_repo):
        """Test discovering new recordings."""
        # Mock API client responses
        mock_users = [
            {'id': 'user1', 'email': 'user1@example.com', 'display_name': 'User One'},
            {'id': 'user2', 'email': 'user2@example.com', 'display_name': 'User Two'}
        ]
        
        mock_recordings_user1 = [
            {
                'uuid': 'rec1',
                'id': 'meet1',
                'topic': 'Meeting 1',
                'start_time': '2024-01-01T10:00:00Z',
                'duration': 3600,
                'host_id': 'user1',
                'recording_files': []
            }
        ]
        
        mock_recordings_user2 = []
        
        mock_api_client.get_users.return_value = mock_users
        mock_api_client.get_user_recordings.side_effect = [
            mock_recordings_user1, 
            mock_recordings_user2
        ]
        
        # Mock database responses
        mock_db_repo.get_recording_by_uuid.return_value = None  # New recording
        
        recordings = recording_manager.discover_new_recordings()
        
        assert len(recordings) == 1
        assert recordings[0]['uuid'] == 'rec1'
        assert recordings[0]['topic'] == 'Meeting 1'
        
        # Verify API calls
        mock_api_client.get_users.assert_called_once()
        assert mock_api_client.get_user_recordings.call_count == 2
        
        # Verify database calls
        mock_db_repo.get_recording_by_uuid.assert_called_with('rec1')
    
    def test_filter_existing_recordings(self, recording_manager, mock_api_client, mock_db_repo):
        """Test filtering out existing recordings."""
        mock_users = [
            {'id': 'user1', 'email': 'user1@example.com', 'display_name': 'User One'}
        ]
        
        mock_recordings = [
            {
                'uuid': 'rec1',
                'id': 'meet1',
                'topic': 'New Meeting',
                'start_time': '2024-01-01T10:00:00Z',
                'duration': 3600,
                'host_id': 'user1',
                'recording_files': []
            },
            {
                'uuid': 'rec2',
                'id': 'meet2',
                'topic': 'Existing Meeting',
                'start_time': '2024-01-01T11:00:00Z',
                'duration': 3600,
                'host_id': 'user1',
                'recording_files': []
            }
        ]
        
        mock_api_client.get_users.return_value = mock_users
        mock_api_client.get_user_recordings.return_value = mock_recordings
        
        # Mock database to return existing recording for rec2
        def mock_get_recording(uuid):
            if uuid == 'rec2':
                return Mock()  # Existing recording
            return None  # New recording
        
        mock_db_repo.get_recording_by_uuid.side_effect = mock_get_recording
        
        recordings = recording_manager.discover_new_recordings()
        
        # Should only return the new recording (rec1)
        assert len(recordings) == 1
        assert recordings[0]['uuid'] == 'rec1'
    
    def test_filter_by_date_range(self, recording_manager, mock_api_client, mock_db_repo):
        """Test filtering recordings by date range."""
        mock_users = [
            {'id': 'user1', 'email': 'user1@example.com', 'display_name': 'User One'}
        ]
        
        # Create recordings with different dates
        today = datetime.now()
        old_date = (today - timedelta(days=10)).strftime('%Y-%m-%dT%H:%M:%SZ')
        recent_date = (today - timedelta(days=2)).strftime('%Y-%m-%dT%H:%M:%SZ')
        
        mock_recordings = [
            {
                'uuid': 'rec1',
                'id': 'meet1',
                'topic': 'Old Meeting',
                'start_time': old_date,
                'duration': 3600,
                'host_id': 'user1',
                'recording_files': []
            },
            {
                'uuid': 'rec2',
                'id': 'meet2',
                'topic': 'Recent Meeting',
                'start_time': recent_date,
                'duration': 3600,
                'host_id': 'user1',
                'recording_files': []
            }
        ]
        
        mock_api_client.get_users.return_value = mock_users
        mock_api_client.get_user_recordings.return_value = mock_recordings
        mock_db_repo.get_recording_by_uuid.return_value = None
        
        # Test with 7-day filter
        recordings = recording_manager.discover_new_recordings(days_back=7)
        
        # Should only include the recent recording
        assert len(recordings) == 1
        assert recordings[0]['uuid'] == 'rec2'
        assert recordings[0]['topic'] == 'Recent Meeting'
    
    def test_save_users_to_database(self, recording_manager, mock_api_client, mock_db_repo):
        """Test saving users to database."""
        mock_users = [
            {
                'id': 'user1',
                'email': 'user1@example.com',
                'display_name': 'User One',
                'dept': 'Engineering'
            },
            {
                'id': 'user2',
                'email': 'user2@example.com',
                'display_name': 'User Two',
                'dept': 'Marketing'
            }
        ]
        
        mock_api_client.get_users.return_value = mock_users
        mock_api_client.get_user_recordings.return_value = []
        mock_db_repo.get_recording_by_uuid.return_value = None
        
        recording_manager.discover_new_recordings()
        
        # Verify users were saved
        assert mock_db_repo.save_user.call_count == 2
        
        # Check the user data passed to save_user
        saved_users = [call.args[0] for call in mock_db_repo.save_user.call_args_list]
        assert saved_users[0].user_id == 'user1'
        assert saved_users[0].email == 'user1@example.com'
        assert saved_users[1].user_id == 'user2'
        assert saved_users[1].department == 'Marketing'


if __name__ == '__main__':
    pytest.main([__file__])