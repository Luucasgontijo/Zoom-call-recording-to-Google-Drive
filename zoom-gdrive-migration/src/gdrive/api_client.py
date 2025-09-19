"""Google Drive API client for folder and file management."""

import logging
import os
import pickle
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ..config import config

logger = logging.getLogger(__name__)

# Scopes required for Google Drive access
SCOPES = ['https://www.googleapis.com/auth/drive']


class GoogleDriveError(Exception):
    """Custom exception for Google Drive API errors."""
    
    def __init__(self, message: str, status_code: Optional[int] = None, error_details: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.error_details = error_details


class GoogleDriveAuthenticator:
    """Handles Google Drive API authentication."""
    
    def __init__(self, credentials_file: Path, token_file: Path):
        self.credentials_file = credentials_file
        self.token_file = token_file
        self.credentials = None
    
    def authenticate(self) -> Credentials:
        """Authenticate with Google Drive API."""
        self.credentials = None
        
        # Load existing token
        if self.token_file.exists():
            try:
                with open(self.token_file, 'rb') as token:
                    self.credentials = pickle.load(token)
                logger.debug("Loaded existing Google Drive credentials")
            except Exception as e:
                logger.warning(f"Failed to load existing credentials: {e}")
        
        # If there are no valid credentials, get new ones
        if not self.credentials or not self.credentials.valid:
            if self.credentials and self.credentials.expired and self.credentials.refresh_token:
                try:
                    self.credentials.refresh(Request())
                    logger.debug("Refreshed Google Drive credentials")
                except Exception as e:
                    logger.warning(f"Failed to refresh credentials: {e}")
                    self.credentials = None
            
            if not self.credentials:
                if not self.credentials_file.exists():
                    raise GoogleDriveError(f"Credentials file not found: {self.credentials_file}")
                
                flow = InstalledAppFlow.from_client_secrets_file(str(self.credentials_file), SCOPES)
                self.credentials = flow.run_local_server(port=0)
                logger.info("Obtained new Google Drive credentials")
            
            # Save the credentials for next run
            try:
                self.token_file.parent.mkdir(parents=True, exist_ok=True)
                with open(self.token_file, 'wb') as token:
                    pickle.dump(self.credentials, token)
                logger.debug("Saved Google Drive credentials")
            except Exception as e:
                logger.warning(f"Failed to save credentials: {e}")
        
        return self.credentials


class GoogleDriveClient:
    """Google Drive API client for managing folders and files."""
    
    def __init__(self, credentials_file: Optional[Path] = None, token_file: Optional[Path] = None):
        """Initialize Google Drive client."""
        self.credentials_file = credentials_file or config.google_drive_credentials_file
        self.token_file = token_file or config.google_drive_token_file
        
        if not self.credentials_file.exists():
            raise GoogleDriveError(f"Google Drive credentials file not found: {self.credentials_file}")
        
        self.authenticator = GoogleDriveAuthenticator(self.credentials_file, self.token_file)
        self.service = None
        self._initialize_service()
    
    def _initialize_service(self):
        """Initialize the Google Drive service."""
        try:
            credentials = self.authenticator.authenticate()
            self.service = build('drive', 'v3', credentials=credentials)
            logger.info("Google Drive service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Google Drive service: {e}")
            raise GoogleDriveError(f"Failed to initialize Google Drive service: {e}")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type(HttpError)
    )
    def _execute_request(self, request):
        """Execute a Google Drive API request with retry logic."""
        try:
            return request.execute()
        except HttpError as e:
            if e.resp.status == 401:
                # Token might be expired, try to refresh
                logger.warning("Received 401, refreshing credentials")
                self._initialize_service()
                raise
            elif e.resp.status == 429:
                # Rate limited
                logger.warning("Rate limited by Google Drive API")
                raise
            else:
                logger.error(f"Google Drive API error: {e}")
                raise GoogleDriveError(f"Google Drive API error: {e}", e.resp.status)
    
    def find_folder_by_name(self, folder_name: str, parent_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Find a folder by name, optionally within a specific parent folder."""
        try:
            query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
            
            if parent_id:
                query += f" and '{parent_id}' in parents"
            
            request = self.service.files().list(
                q=query,
                spaces='drive',
                fields='files(id, name, parents)'
            )
            
            result = self._execute_request(request)
            files = result.get('files', [])
            
            if files:
                logger.debug(f"Found folder '{folder_name}': {files[0]['id']}")
                return files[0]
            
            logger.debug(f"Folder '{folder_name}' not found")
            return None
            
        except Exception as e:
            logger.error(f"Error finding folder '{folder_name}': {e}")
            raise GoogleDriveError(f"Failed to find folder: {e}")
    
    def create_folder(self, folder_name: str, parent_id: Optional[str] = None) -> Dict[str, Any]:
        """Create a new folder."""
        try:
            folder_metadata = {
                'name': folder_name,
                'mimeType': 'application/vnd.google-apps.folder'
            }
            
            if parent_id:
                folder_metadata['parents'] = [parent_id]
            
            request = self.service.files().create(
                body=folder_metadata,
                fields='id, name, parents'
            )
            
            folder = self._execute_request(request)
            logger.info(f"Created folder '{folder_name}': {folder['id']}")
            return folder
            
        except Exception as e:
            logger.error(f"Error creating folder '{folder_name}': {e}")
            raise GoogleDriveError(f"Failed to create folder: {e}")
    
    def ensure_folder_exists(self, folder_name: str, parent_id: Optional[str] = None) -> Dict[str, Any]:
        """Ensure a folder exists, creating it if necessary."""
        folder = self.find_folder_by_name(folder_name, parent_id)
        
        if not folder:
            folder = self.create_folder(folder_name, parent_id)
        
        return folder
    
    def get_folder_path(self, folder_id: str) -> str:
        """Get the full path of a folder."""
        try:
            path_parts = []
            current_id = folder_id
            
            while current_id:
                request = self.service.files().get(
                    fileId=current_id,
                    fields='id, name, parents'
                )
                
                folder_info = self._execute_request(request)
                path_parts.insert(0, folder_info['name'])
                
                parents = folder_info.get('parents', [])
                current_id = parents[0] if parents else None
                
                # Stop at root or if we hit a shared drive
                if not current_id or current_id == folder_id:  # Prevent infinite loop
                    break
            
            return "/" + "/".join(path_parts)
            
        except Exception as e:
            logger.error(f"Error getting folder path for {folder_id}: {e}")
            return f"/Unknown/{folder_id}"
    
    def setup_zoom_recordings_structure(self) -> Tuple[str, str]:
        """
        Set up the main Zoom recordings folder structure.
        
        Returns:
            Tuple of (folder_id, folder_path)
        """
        try:
            # Find or create main Zoom recordings folder
            main_folder_name = config.google_drive.parent_folder_name
            main_folder = self.ensure_folder_exists(main_folder_name)
            
            folder_path = self.get_folder_path(main_folder['id'])
            
            logger.info(f"Zoom recordings main folder: {folder_path} ({main_folder['id']})")
            return main_folder['id'], folder_path
            
        except Exception as e:
            logger.error(f"Failed to setup Zoom recordings structure: {e}")
            raise GoogleDriveError(f"Failed to setup folder structure: {e}")
    
    def setup_user_folder(self, user_email: str, main_folder_id: str) -> Tuple[str, str]:
        """
        Set up a user-specific folder within the main Zoom recordings folder.
        
        Returns:
            Tuple of (folder_id, folder_path)
        """
        try:
            # Use email as folder name (clean it up if needed)
            folder_name = user_email.replace("@", "_at_")
            user_folder = self.ensure_folder_exists(folder_name, main_folder_id)
            
            folder_path = self.get_folder_path(user_folder['id'])
            
            logger.debug(f"User folder for {user_email}: {folder_path}")
            return user_folder['id'], folder_path
            
        except Exception as e:
            logger.error(f"Failed to setup user folder for {user_email}: {e}")
            raise GoogleDriveError(f"Failed to setup user folder: {e}")
    
    def setup_meeting_folder(self, meeting_topic: str, start_time: str, meeting_id: str, 
                           user_folder_id: str) -> Tuple[str, str]:
        """
        Set up a meeting-specific folder within the user's folder.
        
        Returns:
            Tuple of (folder_id, folder_path)
        """
        try:
            # Clean up topic for folder name
            clean_topic = self._clean_folder_name(meeting_topic)
            
            # Format folder name using configured pattern
            folder_name = config.google_drive.folder_name_pattern.format(
                topic=clean_topic,
                start_time=start_time,
                meeting_id=meeting_id
            )
            
            # Ensure folder name isn't too long
            if len(folder_name) > 200:
                folder_name = folder_name[:200] + "..."
            
            meeting_folder = self.ensure_folder_exists(folder_name, user_folder_id)
            folder_path = self.get_folder_path(meeting_folder['id'])
            
            logger.debug(f"Meeting folder: {folder_path}")
            return meeting_folder['id'], folder_path
            
        except Exception as e:
            logger.error(f"Failed to setup meeting folder: {e}")
            raise GoogleDriveError(f"Failed to setup meeting folder: {e}")
    
    def _clean_folder_name(self, name: str) -> str:
        """Clean a string to be safe for use as a folder name."""
        # Remove or replace invalid characters
        invalid_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']
        clean_name = name
        
        for char in invalid_chars:
            clean_name = clean_name.replace(char, '_')
        
        # Remove excessive whitespace
        clean_name = ' '.join(clean_name.split())
        
        # Ensure it's not empty
        if not clean_name.strip():
            clean_name = "Untitled"
        
        return clean_name
    
    def get_file_info(self, file_id: str) -> Optional[Dict[str, Any]]:
        """Get information about a file."""
        try:
            request = self.service.files().get(
                fileId=file_id,
                fields='id, name, size, md5Checksum, createdTime, modifiedTime'
            )
            
            file_info = self._execute_request(request)
            return file_info
            
        except HttpError as e:
            if e.resp.status == 404:
                logger.warning(f"File {file_id} not found")
                return None
            logger.error(f"Error getting file info for {file_id}: {e}")
            raise GoogleDriveError(f"Failed to get file info: {e}")
        except Exception as e:
            logger.error(f"Error getting file info for {file_id}: {e}")
            return None
    
    def verify_file_upload(self, file_id: str, expected_size: int) -> bool:
        """Verify that a file was uploaded correctly."""
        try:
            file_info = self.get_file_info(file_id)
            
            if not file_info:
                logger.error(f"File {file_id} not found for verification")
                return False
            
            actual_size = int(file_info.get('size', 0))
            
            if actual_size != expected_size:
                logger.error(f"File size mismatch for {file_id}: expected {expected_size}, got {actual_size}")
                return False
            
            logger.debug(f"File {file_id} verification successful: {actual_size} bytes")
            return True
            
        except Exception as e:
            logger.error(f"Error verifying file {file_id}: {e}")
            return False
    
    def list_files_in_folder(self, folder_id: str, name_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """List files in a folder."""
        try:
            query = f"'{folder_id}' in parents and trashed=false"
            
            if name_filter:
                query += f" and name contains '{name_filter}'"
            
            request = self.service.files().list(
                q=query,
                spaces='drive',
                fields='files(id, name, size, createdTime)'
            )
            
            result = self._execute_request(request)
            files = result.get('files', [])
            
            logger.debug(f"Found {len(files)} files in folder {folder_id}")
            return files
            
        except Exception as e:
            logger.error(f"Error listing files in folder {folder_id}: {e}")
            return []
    
    def delete_file(self, file_id: str) -> bool:
        """Delete a file."""
        try:
            request = self.service.files().delete(fileId=file_id)
            self._execute_request(request)
            
            logger.debug(f"Deleted file {file_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting file {file_id}: {e}")
            return False
    
    def get_storage_quota(self) -> Dict[str, int]:
        """Get Google Drive storage quota information."""
        try:
            request = self.service.about().get(fields='storageQuota')
            result = self._execute_request(request)
            
            quota = result.get('storageQuota', {})
            return {
                'limit': int(quota.get('limit', 0)),
                'usage': int(quota.get('usage', 0)),
                'usageInDrive': int(quota.get('usageInDrive', 0))
            }
            
        except Exception as e:
            logger.error(f"Error getting storage quota: {e}")
            return {}