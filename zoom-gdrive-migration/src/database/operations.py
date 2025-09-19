"""Database operations and session management."""

import logging
from contextlib import contextmanager
from typing import List, Optional, Generator, Dict, Any

from sqlalchemy import create_engine, and_, or_
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import SQLAlchemyError

from ..config import config
from .models import Base, Recording, RecordingFile, ZoomUser, MigrationLog, MigrationRun, RecordingStatus

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages database connections and operations."""
    
    def __init__(self, database_url: Optional[str] = None):
        """Initialize database manager."""
        self.database_url = database_url or config.database_url
        self.engine = create_engine(
            self.database_url,
            pool_size=config.database.connection_pool_size,
            max_overflow=config.database.max_overflow,
            pool_timeout=config.database.pool_timeout,
            echo=config.log_level == "DEBUG"
        )
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
    
    def create_tables(self):
        """Create all database tables."""
        try:
            Base.metadata.create_all(bind=self.engine)
            logger.info("Database tables created successfully")
        except SQLAlchemyError as e:
            logger.error(f"Failed to create database tables: {e}")
            raise
    
    def drop_tables(self):
        """Drop all database tables."""
        try:
            Base.metadata.drop_all(bind=self.engine)
            logger.info("Database tables dropped successfully")
        except SQLAlchemyError as e:
            logger.error(f"Failed to drop database tables: {e}")
            raise
    
    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """Get a database session with automatic cleanup."""
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database session error: {e}")
            raise
        finally:
            session.close()


# Global database manager instance
db_manager = DatabaseManager()


class UserRepository:
    """Repository for Zoom user operations."""
    
    def __init__(self, db_manager: DatabaseManager = db_manager):
        self.db_manager = db_manager
    
    def create_or_update_user(self, user_data: Dict[str, Any]) -> ZoomUser:
        """Create or update a Zoom user."""
        with self.db_manager.get_session() as session:
            user = session.query(ZoomUser).filter(ZoomUser.id == user_data['id']).first()
            
            if user:
                # Update existing user
                for key, value in user_data.items():
                    if hasattr(user, key):
                        setattr(user, key, value)
                logger.debug(f"Updated user: {user.email}")
            else:
                # Create new user
                user = ZoomUser(**user_data)
                session.add(user)
                logger.info(f"Created new user: {user.email}")
            
            session.flush()
            return user
    
    def get_user_by_id(self, user_id: str) -> Optional[ZoomUser]:
        """Get user by Zoom user ID."""
        with self.db_manager.get_session() as session:
            return session.query(ZoomUser).filter(ZoomUser.id == user_id).first()
    
    def get_user_by_email(self, email: str) -> Optional[ZoomUser]:
        """Get user by email."""
        with self.db_manager.get_session() as session:
            return session.query(ZoomUser).filter(ZoomUser.email == email).first()
    
    def get_all_active_users(self) -> List[ZoomUser]:
        """Get all active users."""
        with self.db_manager.get_session() as session:
            return session.query(ZoomUser).filter(ZoomUser.is_active == True).all()
    
    def update_gdrive_folder(self, user_id: str, folder_id: str, folder_path: str):
        """Update user's Google Drive folder information."""
        with self.db_manager.get_session() as session:
            user = session.query(ZoomUser).filter(ZoomUser.id == user_id).first()
            if user:
                user.gdrive_folder_id = folder_id
                user.gdrive_folder_path = folder_path
                logger.debug(f"Updated Google Drive folder for user {user.email}: {folder_path}")


class RecordingRepository:
    """Repository for recording operations."""
    
    def __init__(self, db_manager: DatabaseManager = db_manager):
        self.db_manager = db_manager
    
    def create_or_update_recording(self, recording_data: Dict[str, Any]) -> Recording:
        """Create or update a recording."""
        with self.db_manager.get_session() as session:
            recording = session.query(Recording).filter(
                Recording.meeting_uuid == recording_data['meeting_uuid']
            ).first()
            
            if recording:
                # Update existing recording
                for key, value in recording_data.items():
                    if hasattr(recording, key) and key != 'id':
                        setattr(recording, key, value)
                logger.debug(f"Updated recording: {recording.meeting_uuid}")
            else:
                # Create new recording
                recording = Recording(**recording_data)
                session.add(recording)
                logger.info(f"Created new recording: {recording.meeting_uuid}")
            
            session.flush()
            return recording
    
    def get_recording_by_uuid(self, meeting_uuid: str) -> Optional[Recording]:
        """Get recording by meeting UUID."""
        with self.db_manager.get_session() as session:
            return session.query(Recording).filter(Recording.meeting_uuid == meeting_uuid).first()
    
    def get_recordings_by_status(self, status: RecordingStatus) -> List[Recording]:
        """Get recordings by status."""
        with self.db_manager.get_session() as session:
            return session.query(Recording).filter(Recording.status == status.value).all()
    
    def get_pending_recordings(self, limit: Optional[int] = None) -> List[Recording]:
        """Get recordings that need to be processed."""
        with self.db_manager.get_session() as session:
            query = session.query(Recording).filter(
                or_(
                    Recording.status == RecordingStatus.PENDING.value,
                    Recording.status == RecordingStatus.FAILED.value
                )
            ).order_by(Recording.zoom_created_at.asc())
            
            if limit:
                query = query.limit(limit)
            
            return query.all()
    
    def update_recording_status(self, recording_id: int, status: RecordingStatus, error_message: Optional[str] = None):
        """Update recording status."""
        with self.db_manager.get_session() as session:
            recording = session.query(Recording).filter(Recording.id == recording_id).first()
            if recording:
                recording.status = status.value
                if error_message:
                    recording.error_message = error_message
                    recording.retry_count += 1
                logger.debug(f"Updated recording {recording.meeting_uuid} status to {status.value}")
    
    def get_recordings_for_user(self, user_id: str, status: Optional[RecordingStatus] = None) -> List[Recording]:
        """Get recordings for a specific user."""
        with self.db_manager.get_session() as session:
            query = session.query(Recording).filter(Recording.user_id == user_id)
            
            if status:
                query = query.filter(Recording.status == status.value)
            
            return query.order_by(Recording.start_time.desc()).all()


class RecordingFileRepository:
    """Repository for recording file operations."""
    
    def __init__(self, db_manager: DatabaseManager = db_manager):
        self.db_manager = db_manager
    
    def create_or_update_file(self, file_data: Dict[str, Any]) -> RecordingFile:
        """Create or update a recording file."""
        with self.db_manager.get_session() as session:
            file_obj = session.query(RecordingFile).filter(
                RecordingFile.zoom_file_id == file_data['zoom_file_id']
            ).first()
            
            if file_obj:
                # Update existing file
                for key, value in file_data.items():
                    if hasattr(file_obj, key) and key != 'id':
                        setattr(file_obj, key, value)
                logger.debug(f"Updated file: {file_obj.zoom_file_id}")
            else:
                # Create new file
                file_obj = RecordingFile(**file_data)
                session.add(file_obj)
                logger.debug(f"Created new file: {file_obj.zoom_file_id}")
            
            session.flush()
            return file_obj
    
    def get_files_for_recording(self, recording_id: int) -> List[RecordingFile]:
        """Get all files for a recording."""
        with self.db_manager.get_session() as session:
            return session.query(RecordingFile).filter(
                RecordingFile.recording_id == recording_id
            ).all()
    
    def update_file_status(self, file_id: int, status_type: str, status: str, error_message: Optional[str] = None):
        """Update file status (download_status, upload_status, verification_status)."""
        with self.db_manager.get_session() as session:
            file_obj = session.query(RecordingFile).filter(RecordingFile.id == file_id).first()
            if file_obj and hasattr(file_obj, status_type):
                setattr(file_obj, status_type, status)
                if error_message:
                    file_obj.error_message = error_message
                    file_obj.retry_count += 1
                logger.debug(f"Updated file {file_obj.zoom_file_id} {status_type} to {status}")


class MigrationRunRepository:
    """Repository for migration run tracking."""
    
    def __init__(self, db_manager: DatabaseManager = db_manager):
        self.db_manager = db_manager
    
    def create_migration_run(self, config_snapshot: str) -> MigrationRun:
        """Create a new migration run."""
        with self.db_manager.get_session() as session:
            run = MigrationRun(config_snapshot=config_snapshot)
            session.add(run)
            session.flush()
            logger.info(f"Created migration run: {run.id}")
            return run
    
    def update_migration_run(self, run_id: int, **kwargs):
        """Update migration run statistics."""
        with self.db_manager.get_session() as session:
            run = session.query(MigrationRun).filter(MigrationRun.id == run_id).first()
            if run:
                for key, value in kwargs.items():
                    if hasattr(run, key):
                        setattr(run, key, value)
                logger.debug(f"Updated migration run {run_id}")
    
    def get_latest_migration_runs(self, limit: int = 10) -> List[MigrationRun]:
        """Get the latest migration runs."""
        with self.db_manager.get_session() as session:
            return session.query(MigrationRun).order_by(
                MigrationRun.started_at.desc()
            ).limit(limit).all()


class LogRepository:
    """Repository for migration logs."""
    
    def __init__(self, db_manager: DatabaseManager = db_manager):
        self.db_manager = db_manager
    
    def create_log(self, level: str, message: str, component: str = None, **kwargs) -> MigrationLog:
        """Create a log entry."""
        with self.db_manager.get_session() as session:
            log_data = {
                'level': level,
                'message': message,
                'component': component,
                **kwargs
            }
            log_entry = MigrationLog(**log_data)
            session.add(log_entry)
            session.flush()
            return log_entry
    
    def get_logs_for_recording(self, recording_id: int) -> List[MigrationLog]:
        """Get all logs for a recording."""
        with self.db_manager.get_session() as session:
            return session.query(MigrationLog).filter(
                MigrationLog.recording_id == recording_id
            ).order_by(MigrationLog.created_at.desc()).all()
    
    def get_recent_errors(self, limit: int = 50) -> List[MigrationLog]:
        """Get recent error logs."""
        with self.db_manager.get_session() as session:
            return session.query(MigrationLog).filter(
                MigrationLog.level == 'ERROR'
            ).order_by(MigrationLog.created_at.desc()).limit(limit).all()


# Repository instances
user_repo = UserRepository()
recording_repo = RecordingRepository()
file_repo = RecordingFileRepository()
run_repo = MigrationRunRepository()
log_repo = LogRepository()