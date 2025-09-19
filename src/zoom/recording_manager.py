"""Zoom recording manager for handling recording lifecycle."""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple

from .api_client import ZoomAPIClient, ZoomAPIError
from ..config import config
from ..database import recording_repo, file_repo, user_repo, RecordingStatus

logger = logging.getLogger(__name__)


class ZoomRecordingManager:
    """Manages Zoom recordings discovery, processing, and lifecycle."""
    
    def __init__(self, api_client: Optional[ZoomAPIClient] = None):
        """Initialize recording manager."""
        self.api_client = api_client or ZoomAPIClient()
        self.recording_age_days = config.migration.recording_age_days
    
    def discover_recordings(self, user_filter: Optional[str] = None, 
                          from_date: Optional[datetime] = None,
                          to_date: Optional[datetime] = None) -> Tuple[int, int]:
        """
        Discover recordings that need to be migrated.
        
        Returns:
            Tuple of (total_discovered, new_recordings)
        """
        logger.info("Starting recording discovery")
        
        # Calculate date range if not provided
        if not to_date:
            to_date = datetime.now() - timedelta(days=self.recording_age_days)
        
        if not from_date:
            # Look back 30 days from the to_date
            from_date = to_date - timedelta(days=30)
        
        logger.info(f"Discovering recordings from {from_date.date()} to {to_date.date()}")
        
        total_discovered = 0
        new_recordings = 0
        
        try:
            # Get all users first
            users = self.api_client.get_users()
            logger.info(f"Processing recordings for {len(users)} users")
            
            for user in users:
                user_id = user["id"]
                user_email = user.get("email", "unknown")
                
                # Apply user filter if specified
                if user_filter and user_filter.lower() not in user_email.lower():
                    continue
                
                # Ensure user exists in database
                user_data = {
                    "id": user_id,
                    "email": user_email,
                    "first_name": user.get("first_name", ""),
                    "last_name": user.get("last_name", ""),
                    "display_name": user.get("display_name", ""),
                    "is_active": True
                }
                user_repo.create_or_update_user(user_data)
                
                try:
                    # Get recordings for this user
                    recordings = self.api_client.get_user_recordings(user_id, from_date, to_date)
                    
                    for recording in recordings:
                        discovered, is_new = self._process_discovered_recording(recording, user_id)
                        if discovered:
                            total_discovered += 1
                            if is_new:
                                new_recordings += 1
                
                except ZoomAPIError as e:
                    logger.error(f"Failed to get recordings for user {user_email}: {e}")
                    continue
        
        except Exception as e:
            logger.error(f"Recording discovery failed: {e}")
            raise
        
        logger.info(f"Discovery completed: {total_discovered} total, {new_recordings} new recordings")
        return total_discovered, new_recordings
    
    def _process_discovered_recording(self, recording_data: Dict[str, Any], user_id: str) -> Tuple[bool, bool]:
        """
        Process a discovered recording and store it in the database.
        
        Returns:
            Tuple of (was_processed, is_new_recording)
        """
        try:
            meeting_uuid = recording_data.get("uuid")
            if not meeting_uuid:
                logger.warning("Recording missing UUID, skipping")
                return False, False
            
            # Check if recording already exists
            existing_recording = recording_repo.get_recording_by_uuid(meeting_uuid)
            is_new = existing_recording is None
            
            # Parse recording data
            recording_info = self._parse_recording_data(recording_data, user_id)
            
            # Create or update recording
            recording = recording_repo.create_or_update_recording(recording_info)
            
            # Process recording files
            recording_files = recording_data.get("recording_files", [])
            for file_data in recording_files:
                self._process_recording_file(file_data, recording.id)
            
            logger.debug(f"Processed recording {meeting_uuid} ({'new' if is_new else 'updated'})")
            return True, is_new
            
        except Exception as e:
            logger.error(f"Failed to process recording: {e}")
            return False, False
    
    def _parse_recording_data(self, recording_data: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        """Parse Zoom recording data into database format."""
        start_time = None
        if recording_data.get("start_time"):
            try:
                start_time = datetime.fromisoformat(recording_data["start_time"].replace("Z", "+00:00"))
            except ValueError:
                pass
        
        return {
            "meeting_uuid": recording_data["uuid"],
            "meeting_id": str(recording_data.get("id", "")),
            "topic": recording_data.get("topic", ""),
            "start_time": start_time,
            "duration_minutes": recording_data.get("duration", 0),
            "host_email": recording_data.get("host_email", ""),
            "user_id": user_id,
            "zoom_created_at": start_time,
            "status": RecordingStatus.PENDING.value
        }
    
    def _process_recording_file(self, file_data: Dict[str, Any], recording_id: int):
        """Process individual recording file data."""
        try:
            file_info = {
                "recording_id": recording_id,
                "zoom_file_id": file_data.get("id", ""),
                "file_type": file_data.get("file_type", ""),
                "file_extension": file_data.get("file_extension", ""),
                "download_url": file_data.get("download_url", ""),
                "file_size_bytes": file_data.get("file_size", 0),
                "download_status": "pending",
                "upload_status": "pending",
                "verification_status": "pending"
            }
            
            file_repo.create_or_update_file(file_info)
            
        except Exception as e:
            logger.error(f"Failed to process recording file: {e}")
    
    def get_recordings_to_process(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get recordings that are ready to be processed."""
        recordings = recording_repo.get_pending_recordings(limit)
        
        recording_data = []
        for recording in recordings:
            # Get recording files
            files = file_repo.get_files_for_recording(recording.id)
            
            # Skip if no files
            if not files:
                logger.warning(f"Recording {recording.meeting_uuid} has no files, skipping")
                continue
            
            recording_data.append({
                "recording": recording,
                "files": files
            })
        
        logger.info(f"Found {len(recording_data)} recordings to process")
        return recording_data
    
    def get_recording_download_info(self, meeting_uuid: str) -> Optional[List[Dict[str, Any]]]:
        """Get download information for a recording's files."""
        try:
            # First, enable sharing if configured
            if config.zoom.enable_public_access_temporarily:
                self.api_client.enable_recording_sharing(meeting_uuid)
            
            # Get download URLs
            files = self.api_client.get_recording_download_urls(meeting_uuid)
            
            logger.info(f"Retrieved download URLs for {len(files)} files in recording {meeting_uuid}")
            return files
            
        except ZoomAPIError as e:
            logger.error(f"Failed to get download URLs for recording {meeting_uuid}: {e}")
            return None
    
    def update_recording_files_with_download_urls(self, meeting_uuid: str) -> bool:
        """Update database with current download URLs for a recording."""
        try:
            recording = recording_repo.get_recording_by_uuid(meeting_uuid)
            if not recording:
                logger.error(f"Recording {meeting_uuid} not found in database")
                return False
            
            # Get current download URLs from Zoom
            zoom_files = self.get_recording_download_info(meeting_uuid)
            if not zoom_files:
                return False
            
            # Update existing files with download URLs
            db_files = file_repo.get_files_for_recording(recording.id)
            
            for db_file in db_files:
                # Find matching zoom file
                matching_zoom_file = None
                for zoom_file in zoom_files:
                    if zoom_file.get("id") == db_file.zoom_file_id:
                        matching_zoom_file = zoom_file
                        break
                
                if matching_zoom_file:
                    # Update file with current download URL
                    file_repo.create_or_update_file({
                        "id": db_file.id,
                        "zoom_file_id": db_file.zoom_file_id,
                        "recording_id": recording.id,
                        "download_url": matching_zoom_file.get("download_url", ""),
                        "file_size_bytes": matching_zoom_file.get("file_size", db_file.file_size_bytes),
                        "file_type": matching_zoom_file.get("file_type", db_file.file_type),
                        "file_extension": matching_zoom_file.get("file_extension", db_file.file_extension)
                    })
                else:
                    logger.warning(f"File {db_file.zoom_file_id} not found in current Zoom response")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to update recording files: {e}")
            return False
    
    def mark_recording_for_deletion(self, meeting_uuid: str, delay_minutes: Optional[int] = None) -> bool:
        """Mark a recording for deletion after the specified delay."""
        try:
            recording = recording_repo.get_recording_by_uuid(meeting_uuid)
            if not recording:
                logger.error(f"Recording {meeting_uuid} not found")
                return False
            
            # Update status to indicate ready for deletion
            recording_repo.update_recording_status(
                recording.id, 
                RecordingStatus.COMPLETED,
                None
            )
            
            # TODO: Implement delayed deletion mechanism (could be a separate job)
            # For now, we'll just mark as completed
            
            logger.info(f"Recording {meeting_uuid} marked for deletion")
            return True
            
        except Exception as e:
            logger.error(f"Failed to mark recording for deletion: {e}")
            return False
    
    def delete_recording_from_zoom(self, meeting_uuid: str, permanent: bool = False) -> bool:
        """Delete recording from Zoom."""
        try:
            success = self.api_client.delete_recording(meeting_uuid, permanent)
            
            if success:
                # Update database to reflect deletion
                recording = recording_repo.get_recording_by_uuid(meeting_uuid)
                if recording:
                    recording_repo.update_recording_status(
                        recording.id,
                        RecordingStatus.DELETED_FROM_ZOOM,
                        None
                    )
                
                logger.info(f"Successfully deleted recording {meeting_uuid} from Zoom")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to delete recording from Zoom: {e}")
            return False
    
    def cleanup_recording_sharing(self, meeting_uuid: str) -> bool:
        """Disable sharing for a recording after processing."""
        try:
            if config.zoom.enable_public_access_temporarily:
                return self.api_client.disable_recording_sharing(meeting_uuid)
            return True
            
        except Exception as e:
            logger.error(f"Failed to cleanup sharing for recording {meeting_uuid}: {e}")
            return False