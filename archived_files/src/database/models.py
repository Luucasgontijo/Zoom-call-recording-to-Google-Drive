"""Database models for Zoom to Google Drive migration."""

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import (
    Column, Integer, String, DateTime, Boolean, Float, Text, 
    ForeignKey, create_engine, Index
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from sqlalchemy.sql import func

Base = declarative_base()


class RecordingStatus(str, Enum):
    """Recording migration status."""
    PENDING = "pending"
    DOWNLOADING = "downloading"
    DOWNLOADED = "downloaded"
    UPLOADING = "uploading"
    UPLOADED = "uploaded"
    VERIFIED = "verified"
    COMPLETED = "completed"
    FAILED = "failed"
    DELETED_FROM_ZOOM = "deleted_from_zoom"


class ZoomUser(Base):
    """Zoom user information."""
    
    __tablename__ = "zoom_users"
    
    id = Column(String(100), primary_key=True)  # Zoom user ID
    email = Column(String(255), unique=True, nullable=False)
    first_name = Column(String(100))
    last_name = Column(String(100))
    display_name = Column(String(200))
    is_active = Column(Boolean, default=True)
    gdrive_folder_id = Column(String(100))  # Google Drive folder ID for this user
    gdrive_folder_path = Column(String(500))  # Full path in Google Drive
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    recordings = relationship("Recording", back_populates="user")
    
    def __repr__(self):
        return f"<ZoomUser(id='{self.id}', email='{self.email}')>"


class Recording(Base):
    """Zoom recording information and migration status."""
    
    __tablename__ = "recordings"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_uuid = Column(String(100), unique=True, nullable=False)  # Zoom meeting UUID
    meeting_id = Column(String(50), nullable=False)  # Zoom meeting ID
    topic = Column(String(500))
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    duration_minutes = Column(Integer)
    host_email = Column(String(255))
    user_id = Column(String(100), ForeignKey("zoom_users.id"), nullable=False)
    
    # Google Drive information
    gdrive_folder_id = Column(String(100))  # Meeting-specific folder in Google Drive
    gdrive_folder_path = Column(String(1000))  # Full path to meeting folder
    
    # Migration status
    status = Column(String(50), default=RecordingStatus.PENDING.value)
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)
    
    # Timestamps
    zoom_created_at = Column(DateTime)  # When recording was created in Zoom
    discovered_at = Column(DateTime, default=func.now())  # When we first found this recording
    download_started_at = Column(DateTime)
    download_completed_at = Column(DateTime)
    upload_started_at = Column(DateTime)
    upload_completed_at = Column(DateTime)
    verification_completed_at = Column(DateTime)
    deleted_from_zoom_at = Column(DateTime)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    user = relationship("ZoomUser", back_populates="recordings")
    files = relationship("RecordingFile", back_populates="recording", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index('idx_recording_status', 'status'),
        Index('idx_recording_user_status', 'user_id', 'status'),
        Index('idx_recording_start_time', 'start_time'),
        Index('idx_recording_meeting_uuid', 'meeting_uuid'),
    )
    
    def __repr__(self):
        return f"<Recording(meeting_uuid='{self.meeting_uuid}', topic='{self.topic}', status='{self.status}')>"


class RecordingFile(Base):
    """Individual files within a Zoom recording."""
    
    __tablename__ = "recording_files"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    recording_id = Column(Integer, ForeignKey("recordings.id"), nullable=False)
    
    # Zoom file information
    zoom_file_id = Column(String(100), unique=True, nullable=False)
    file_type = Column(String(50))  # MP4, M4A, CHAT, TRANSCRIPT, etc.
    file_extension = Column(String(10))
    download_url = Column(String(1000))
    file_size_bytes = Column(Integer)
    
    # Local temporary file information
    local_file_path = Column(String(1000))
    local_file_size_bytes = Column(Integer)
    
    # Google Drive file information
    gdrive_file_id = Column(String(100))
    gdrive_file_name = Column(String(500))
    gdrive_file_path = Column(String(1000))
    gdrive_file_size_bytes = Column(Integer)
    
    # File processing status
    download_status = Column(String(50), default="pending")
    upload_status = Column(String(50), default="pending")
    verification_status = Column(String(50), default="pending")
    
    # Checksums for integrity verification
    zoom_file_checksum = Column(String(100))  # If available from Zoom
    local_file_checksum = Column(String(100))
    gdrive_file_checksum = Column(String(100))
    
    # Timestamps
    download_started_at = Column(DateTime)
    download_completed_at = Column(DateTime)
    upload_started_at = Column(DateTime)
    upload_completed_at = Column(DateTime)
    verification_completed_at = Column(DateTime)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Error tracking
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)
    
    # Relationships
    recording = relationship("Recording", back_populates="files")
    
    # Indexes
    __table_args__ = (
        Index('idx_file_recording_id', 'recording_id'),
        Index('idx_file_zoom_file_id', 'zoom_file_id'),
        Index('idx_file_download_status', 'download_status'),
        Index('idx_file_upload_status', 'upload_status'),
    )
    
    def __repr__(self):
        return f"<RecordingFile(zoom_file_id='{self.zoom_file_id}', file_type='{self.file_type}')>"


class MigrationLog(Base):
    """Log of migration activities."""
    
    __tablename__ = "migration_logs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    level = Column(String(20), nullable=False)  # INFO, WARNING, ERROR, DEBUG
    message = Column(Text, nullable=False)
    component = Column(String(100))  # zoom_api, gdrive_api, rclone, etc.
    recording_id = Column(Integer, ForeignKey("recordings.id"))
    file_id = Column(Integer, ForeignKey("recording_files.id"))
    user_id = Column(String(100), ForeignKey("zoom_users.id"))
    
    # Additional context
    context_data = Column(Text)  # JSON string with additional context
    exception_trace = Column(Text)  # Full exception traceback if applicable
    
    created_at = Column(DateTime, default=func.now())
    
    # Indexes
    __table_args__ = (
        Index('idx_log_level', 'level'),
        Index('idx_log_component', 'component'),
        Index('idx_log_created_at', 'created_at'),
        Index('idx_log_recording_id', 'recording_id'),
    )
    
    def __repr__(self):
        return f"<MigrationLog(level='{self.level}', component='{self.component}', message='{self.message[:50]}...')>"


class MigrationRun(Base):
    """Track individual migration runs."""
    
    __tablename__ = "migration_runs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    started_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime)
    status = Column(String(50), default="running")  # running, completed, failed
    
    # Statistics
    users_processed = Column(Integer, default=0)
    recordings_discovered = Column(Integer, default=0)
    recordings_processed = Column(Integer, default=0)
    recordings_succeeded = Column(Integer, default=0)
    recordings_failed = Column(Integer, default=0)
    files_processed = Column(Integer, default=0)
    total_bytes_transferred = Column(Integer, default=0)
    
    # Configuration snapshot
    config_snapshot = Column(Text)  # JSON snapshot of configuration used
    
    # Error summary
    error_summary = Column(Text)
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    def __repr__(self):
        return f"<MigrationRun(id={self.id}, started_at='{self.started_at}', status='{self.status}')>"