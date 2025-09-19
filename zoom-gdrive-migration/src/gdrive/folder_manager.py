"""Google Drive folder manager for organizing Zoom recordings."""

import logging
from datetime import datetime
from typing import Dict, Optional, Tuple, Any

from .api_client import GoogleDriveClient, GoogleDriveError
from ..config import config
from ..database import user_repo, recording_repo

logger = logging.getLogger(__name__)


class GoogleDriveFolderManager:
    """Manages Google Drive folder structure for Zoom recordings."""
    
    def __init__(self, drive_client: Optional[GoogleDriveClient] = None):
        """Initialize folder manager."""
        self.drive_client = drive_client or GoogleDriveClient()
        self.main_folder_id = None
        self.main_folder_path = None
        self._initialize_main_folder()
    
    def _initialize_main_folder(self):
        """Initialize the main Zoom recordings folder."""
        try:
            self.main_folder_id, self.main_folder_path = self.drive_client.setup_zoom_recordings_structure()
            logger.info(f"Main Zoom recordings folder: {self.main_folder_path}")
        except GoogleDriveError as e:
            logger.error(f"Failed to initialize main folder: {e}")
            raise
    
    def setup_user_folder(self, user_id: str, user_email: str) -> Tuple[str, str]:
        """
        Set up a user's folder in Google Drive.
        
        Returns:
            Tuple of (folder_id, folder_path)
        """
        try:
            # Check if user already has folder info in database
            user = user_repo.get_user_by_id(user_id)
            if user and user.gdrive_folder_id:
                # Verify folder still exists
                try:
                    folder_info = self.drive_client.get_file_info(user.gdrive_folder_id)
                    if folder_info:
                        logger.debug(f"Using existing folder for user {user_email}: {user.gdrive_folder_path}")
                        return user.gdrive_folder_id, user.gdrive_folder_path
                except:
                    logger.warning(f"Existing folder {user.gdrive_folder_id} for user {user_email} not accessible")
            
            # Create or find user folder
            folder_id, folder_path = self.drive_client.setup_user_folder(user_email, self.main_folder_id)
            
            # Update user record with folder information
            user_repo.update_gdrive_folder(user_id, folder_id, folder_path)
            
            logger.info(f"Set up user folder for {user_email}: {folder_path}")
            return folder_id, folder_path
            
        except Exception as e:
            logger.error(f"Failed to setup user folder for {user_email}: {e}")
            raise GoogleDriveError(f"Failed to setup user folder: {e}")
    
    def setup_meeting_folder(self, recording_id: int, meeting_uuid: str, topic: str, 
                           start_time: datetime, meeting_id: str, user_folder_id: str) -> Tuple[str, str]:
        """
        Set up a meeting-specific folder in Google Drive.
        
        Returns:
            Tuple of (folder_id, folder_path)
        """
        try:
            # Format start time for folder name
            start_time_str = start_time.strftime("%Y-%m-%d_%H-%M") if start_time else "Unknown"
            
            # Clean up topic
            clean_topic = self._clean_topic_for_folder_name(topic)
            
            # Create meeting folder
            folder_id, folder_path = self.drive_client.setup_meeting_folder(
                clean_topic, start_time_str, meeting_id, user_folder_id
            )
            
            # Update recording with folder information
            recording = recording_repo.get_recording_by_uuid(meeting_uuid)
            if recording:
                # Update recording with Google Drive folder info
                recording_repo.create_or_update_recording({
                    "id": recording.id,
                    "meeting_uuid": meeting_uuid,
                    "meeting_id": meeting_id,
                    "topic": topic,
                    "start_time": start_time,
                    "user_id": recording.user_id,
                    "gdrive_folder_id": folder_id,
                    "gdrive_folder_path": folder_path,
                    "status": recording.status
                })
            
            logger.info(f"Set up meeting folder for {meeting_uuid}: {folder_path}")
            return folder_id, folder_path
            
        except Exception as e:
            logger.error(f"Failed to setup meeting folder for {meeting_uuid}: {e}")
            raise GoogleDriveError(f"Failed to setup meeting folder: {e}")
    
    def _clean_topic_for_folder_name(self, topic: str) -> str:
        """Clean meeting topic for use in folder names."""
        if not topic or topic.strip() == "":
            return "Untitled Meeting"
        
        # Clean up common Zoom meeting prefixes
        clean_topic = topic.strip()
        
        # Remove common prefixes
        prefixes_to_remove = [
            "Zoom Meeting",
            "Personal Meeting Room",
            "Meeting with",
            "Call with"
        ]
        
        for prefix in prefixes_to_remove:
            if clean_topic.startswith(prefix):
                clean_topic = clean_topic[len(prefix):].strip()
                break
        
        # If we removed everything, use a default
        if not clean_topic:
            clean_topic = "Meeting"
        
        # Clean for folder name safety
        return self._clean_folder_name(clean_topic)
    
    def _clean_folder_name(self, name: str) -> str:
        """Clean a string to be safe for use as a folder name."""
        # Remove or replace invalid characters
        invalid_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|', '\n', '\r', '\t']
        clean_name = name
        
        for char in invalid_chars:
            clean_name = clean_name.replace(char, '_')
        
        # Remove excessive whitespace and normalize
        clean_name = ' '.join(clean_name.split())
        
        # Limit length
        if len(clean_name) > 100:
            clean_name = clean_name[:100].strip()
        
        # Ensure it's not empty
        if not clean_name.strip():
            clean_name = "Untitled"
        
        return clean_name
    
    def get_folder_structure_for_recording(self, recording_id: int) -> Dict[str, Any]:
        """Get complete folder structure information for a recording."""
        try:
            recording = recording_repo.get_recording_by_uuid(recording_id) if isinstance(recording_id, str) else None
            if not recording:
                # Try to get by ID if it's an integer
                from ..database.operations import db_manager
                with db_manager.get_session() as session:
                    from ..database.models import Recording
                    recording = session.query(Recording).filter(Recording.id == recording_id).first()
            
            if not recording:
                raise GoogleDriveError(f"Recording {recording_id} not found")
            
            # Get user information
            user = user_repo.get_user_by_id(recording.user_id)
            if not user:
                raise GoogleDriveError(f"User {recording.user_id} not found")
            
            # Setup user folder if needed
            user_folder_id, user_folder_path = self.setup_user_folder(user.id, user.email)
            
            # Setup meeting folder if needed
            if not recording.gdrive_folder_id:
                meeting_folder_id, meeting_folder_path = self.setup_meeting_folder(
                    recording.id,
                    recording.meeting_uuid,
                    recording.topic or "Untitled Meeting",
                    recording.start_time,
                    recording.meeting_id,
                    user_folder_id
                )
            else:
                meeting_folder_id = recording.gdrive_folder_id
                meeting_folder_path = recording.gdrive_folder_path
            
            return {
                "main_folder_id": self.main_folder_id,
                "main_folder_path": self.main_folder_path,
                "user_folder_id": user_folder_id,
                "user_folder_path": user_folder_path,
                "meeting_folder_id": meeting_folder_id,
                "meeting_folder_path": meeting_folder_path,
                "user_email": user.email,
                "meeting_topic": recording.topic,
                "meeting_uuid": recording.meeting_uuid
            }
            
        except Exception as e:
            logger.error(f"Failed to get folder structure for recording {recording_id}: {e}")
            raise GoogleDriveError(f"Failed to get folder structure: {e}")
    
    def generate_file_name(self, topic: str, start_time: datetime, file_type: str, 
                          meeting_id: str, file_extension: str = "") -> str:
        """Generate a standardized file name for a recording file."""
        try:
            # Clean topic
            clean_topic = self._clean_topic_for_folder_name(topic)
            
            # Format start time
            start_time_str = start_time.strftime("%Y-%m-%d_%H-%M") if start_time else "Unknown"
            
            # Clean file type
            clean_file_type = file_type.upper() if file_type else "UNKNOWN"
            
            # Generate name using configured pattern
            file_name = config.google_drive.file_name_pattern.format(
                topic=clean_topic,
                start_time=start_time_str,
                file_type=clean_file_type,
                meeting_id=meeting_id
            )
            
            # Add extension if provided
            if file_extension and not file_extension.startswith('.'):
                file_extension = f".{file_extension}"
            
            if file_extension:
                file_name += file_extension
            
            # Ensure file name isn't too long
            if len(file_name) > 200:
                # Truncate the topic part if needed
                base_name = f"{start_time_str} - {clean_file_type} - {meeting_id}"
                if file_extension:
                    base_name += file_extension
                
                if len(base_name) < 200:
                    max_topic_length = 200 - len(base_name) - 3  # 3 for " - "
                    truncated_topic = clean_topic[:max_topic_length]
                    file_name = f"{truncated_topic} - {base_name}"
                else:
                    file_name = base_name
            
            return file_name
            
        except Exception as e:
            logger.error(f"Failed to generate file name: {e}")
            # Fallback to simple name
            return f"{meeting_id}_{file_type}{file_extension}"
    
    def verify_folder_access(self, folder_id: str) -> bool:
        """Verify that we can access a specific folder."""
        try:
            folder_info = self.drive_client.get_file_info(folder_id)
            return folder_info is not None
        except Exception as e:
            logger.error(f"Cannot access folder {folder_id}: {e}")
            return False
    
    def get_storage_info(self) -> Dict[str, Any]:
        """Get Google Drive storage information."""
        try:
            quota_info = self.drive_client.get_storage_quota()
            
            if quota_info:
                usage_gb = quota_info.get('usage', 0) / (1024**3)
                limit_gb = quota_info.get('limit', 0) / (1024**3)
                available_gb = (quota_info.get('limit', 0) - quota_info.get('usage', 0)) / (1024**3)
                
                return {
                    "usage_gb": round(usage_gb, 2),
                    "limit_gb": round(limit_gb, 2),
                    "available_gb": round(available_gb, 2),
                    "usage_percentage": round((usage_gb / limit_gb * 100), 2) if limit_gb > 0 else 0
                }
            
            return {}
            
        except Exception as e:
            logger.error(f"Failed to get storage info: {e}")
            return {}
    
    def cleanup_empty_folders(self, user_folder_id: str) -> int:
        """Clean up empty meeting folders for a user."""
        try:
            files = self.drive_client.list_files_in_folder(user_folder_id)
            deleted_count = 0
            
            for file_info in files:
                # Check if it's a folder
                if file_info.get('mimeType') == 'application/vnd.google-apps.folder':
                    folder_id = file_info['id']
                    folder_files = self.drive_client.list_files_in_folder(folder_id)
                    
                    # If folder is empty, delete it
                    if not folder_files:
                        if self.drive_client.delete_file(folder_id):
                            deleted_count += 1
                            logger.info(f"Deleted empty folder: {file_info['name']}")
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Failed to cleanup empty folders: {e}")
            return 0