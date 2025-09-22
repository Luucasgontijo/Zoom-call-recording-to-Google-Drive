import pytest
import tempfile
import shutil
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database.models import Base, Recording, RecordingFile, ZoomUser, MigrationLog, MigrationRun
from src.database.repository import DatabaseRepository


class TestDatabaseRepository:
    """Test database repository operations."""
    
    @pytest.fixture
    def temp_db(self):
        """Create a temporary in-memory database."""
        engine = create_engine('sqlite:///:memory:', echo=False)
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)
        session = Session()
        
        repo = DatabaseRepository('sqlite:///:memory:')
        repo.engine = engine
        repo.Session = Session
        
        yield repo, session
        
        session.close()
    
    def test_create_tables(self, temp_db):
        """Test table creation."""
        repo, session = temp_db
        repo.create_tables()
        
        # Verify tables exist
        inspector = repo.engine.dialect.get_table_names(repo.engine.connect())
        expected_tables = ['zoom_users', 'recordings', 'recording_files', 
                          'migration_logs', 'migration_runs']
        
        for table in expected_tables:
            assert table in inspector
    
    def test_save_and_get_user(self, temp_db):
        """Test saving and retrieving users."""
        repo, session = temp_db
        
        user = ZoomUser(
            user_id='user123',
            email='test@example.com',
            display_name='Test User',
            department='Engineering'
        )
        
        repo.save_user(user)
        
        retrieved_user = repo.get_user_by_id('user123')
        assert retrieved_user is not None
        assert retrieved_user.email == 'test@example.com'
        assert retrieved_user.display_name == 'Test User'
        assert retrieved_user.department == 'Engineering'
    
    def test_save_and_get_recording(self, temp_db):
        """Test saving and retrieving recordings."""
        repo, session = temp_db
        
        # First save a user
        user = ZoomUser(
            user_id='user123',
            email='test@example.com',
            display_name='Test User'
        )
        repo.save_user(user)
        
        recording = Recording(
            uuid='rec123',
            meeting_id='meet123',
            topic='Test Meeting',
            start_time='2024-01-01T10:00:00Z',
            duration=3600,
            host_id='user123',
            status='pending'
        )
        
        repo.save_recording(recording)
        
        retrieved_recording = repo.get_recording_by_uuid('rec123')
        assert retrieved_recording is not None
        assert retrieved_recording.meeting_id == 'meet123'
        assert retrieved_recording.topic == 'Test Meeting'
        assert retrieved_recording.host_id == 'user123'
        assert retrieved_recording.status == 'pending'
    
    def test_save_recording_file(self, temp_db):
        """Test saving recording files."""
        repo, session = temp_db
        
        # Save user and recording first
        user = ZoomUser(user_id='user123', email='test@example.com', display_name='Test User')
        repo.save_user(user)
        
        recording = Recording(
            uuid='rec123',
            meeting_id='meet123',
            topic='Test Meeting',
            start_time='2024-01-01T10:00:00Z',
            duration=3600,
            host_id='user123'
        )
        repo.save_recording(recording)
        
        recording_file = RecordingFile(
            file_id='file123',
            recording_uuid='rec123',
            file_type='MP4',
            file_size=1024000,
            download_url='https://example.com/download',
            file_path='/gdrive/path/file.mp4',
            status='completed'
        )
        
        repo.save_recording_file(recording_file)
        
        # Verify file was saved
        files = repo.get_recording_files('rec123')
        assert len(files) == 1
        assert files[0].file_id == 'file123'
        assert files[0].file_type == 'MP4'
        assert files[0].file_size == 1024000
    
    def test_migration_run_lifecycle(self, temp_db):
        """Test migration run start and completion."""
        repo, session = temp_db
        
        # Start migration run
        run_id = repo.start_migration_run()
        assert run_id is not None
        
        # Get the run
        run = repo.get_migration_run(run_id)
        assert run is not None
        assert run.status == 'running'
        assert run.start_time is not None
        assert run.end_time is None
        
        # Complete the run
        repo.complete_migration_run(run_id, 'completed', 5, 2, 500.0)
        
        # Verify completion
        completed_run = repo.get_migration_run(run_id)
        assert completed_run.status == 'completed'
        assert completed_run.total_recordings == 5
        assert completed_run.successful_recordings == 2
        assert completed_run.total_size_mb == 500.0
        assert completed_run.end_time is not None
    
    def test_log_migration_event(self, temp_db):
        """Test logging migration events."""
        repo, session = temp_db
        
        run_id = repo.start_migration_run()
        
        repo.log_migration_event(
            run_id=run_id,
            recording_uuid='rec123',
            event_type='download_started',
            message='Starting download of recording rec123',
            status='info'
        )
        
        repo.log_migration_event(
            run_id=run_id,
            recording_uuid='rec123',
            event_type='download_completed',
            message='Download completed successfully',
            status='success'
        )
        
        # Get logs for this run
        logs = repo.get_migration_logs(run_id)
        assert len(logs) == 2
        assert logs[0].event_type == 'download_started'
        assert logs[1].event_type == 'download_completed'
        assert logs[1].status == 'success'
    
    def test_get_pending_recordings(self, temp_db):
        """Test getting recordings with pending status."""
        repo, session = temp_db
        
        # Save user
        user = ZoomUser(user_id='user123', email='test@example.com', display_name='Test User')
        repo.save_user(user)
        
        # Save recordings with different statuses
        recordings = [
            Recording(uuid='rec1', meeting_id='meet1', topic='Meeting 1', 
                     start_time='2024-01-01T10:00:00Z', duration=3600, 
                     host_id='user123', status='pending'),
            Recording(uuid='rec2', meeting_id='meet2', topic='Meeting 2', 
                     start_time='2024-01-01T11:00:00Z', duration=3600, 
                     host_id='user123', status='completed'),
            Recording(uuid='rec3', meeting_id='meet3', topic='Meeting 3', 
                     start_time='2024-01-01T12:00:00Z', duration=3600, 
                     host_id='user123', status='pending'),
        ]
        
        for recording in recordings:
            repo.save_recording(recording)
        
        pending_recordings = repo.get_pending_recordings()
        assert len(pending_recordings) == 2
        assert all(r.status == 'pending' for r in pending_recordings)
    
    def test_get_old_completed_recordings(self, temp_db):
        """Test getting old completed recordings for cleanup."""
        repo, session = temp_db
        
        # Save user
        user = ZoomUser(user_id='user123', email='test@example.com', display_name='Test User')
        repo.save_user(user)
        
        # Save recordings with different completion times
        old_time = datetime.utcnow() - timedelta(hours=200)  # Old enough for cleanup
        recent_time = datetime.utcnow() - timedelta(hours=50)  # Too recent
        
        recordings = [
            Recording(uuid='rec1', meeting_id='meet1', topic='Old Meeting', 
                     start_time='2024-01-01T10:00:00Z', duration=3600, 
                     host_id='user123', status='completed', migrated_at=old_time),
            Recording(uuid='rec2', meeting_id='meet2', topic='Recent Meeting', 
                     start_time='2024-01-01T11:00:00Z', duration=3600, 
                     host_id='user123', status='completed', migrated_at=recent_time),
        ]
        
        for recording in recordings:
            repo.save_recording(recording)
        
        old_recordings = repo.get_old_completed_recordings(hours=168)  # 7 days
        assert len(old_recordings) == 1
        assert old_recordings[0].uuid == 'rec1'
    
    def test_update_recording_status(self, temp_db):
        """Test updating recording status."""
        repo, session = temp_db
        
        # Save user and recording
        user = ZoomUser(user_id='user123', email='test@example.com', display_name='Test User')
        repo.save_user(user)
        
        recording = Recording(
            uuid='rec123',
            meeting_id='meet123',
            topic='Test Meeting',
            start_time='2024-01-01T10:00:00Z',
            duration=3600,
            host_id='user123',
            status='pending'
        )
        repo.save_recording(recording)
        
        # Update status
        repo.update_recording_status('rec123', 'processing')
        
        # Verify update
        updated_recording = repo.get_recording_by_uuid('rec123')
        assert updated_recording.status == 'processing'
        
        # Mark as completed
        repo.mark_recording_completed('rec123')
        
        # Verify completion
        completed_recording = repo.get_recording_by_uuid('rec123')
        assert completed_recording.status == 'completed'
        assert completed_recording.migrated_at is not None
    
    def test_get_migration_statistics(self, temp_db):
        """Test getting migration statistics."""
        repo, session = temp_db
        
        # Create some migration runs with different statuses
        run1 = repo.start_migration_run()
        repo.complete_migration_run(run1, 'completed', 10, 8, 1000.0)
        
        run2 = repo.start_migration_run()
        repo.complete_migration_run(run2, 'completed', 5, 5, 500.0)
        
        run3 = repo.start_migration_run()
        repo.complete_migration_run(run3, 'failed', 3, 0, 0.0)
        
        # Get statistics
        stats = repo.get_migration_statistics(days=30)
        
        assert stats['total_runs'] == 3
        assert stats['successful_runs'] == 2
        assert stats['failed_runs'] == 1
        assert stats['total_recordings_processed'] == 18
        assert stats['total_recordings_successful'] == 13
        assert stats['total_size_gb'] == 1.5  # 1500 MB = 1.5 GB


if __name__ == '__main__':
    pytest.main([__file__])