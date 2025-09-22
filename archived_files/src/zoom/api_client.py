"""Zoom API client for authentication and API interactions."""

import base64
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode

import jwt
import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ..config import config

logger = logging.getLogger(__name__)


class ZoomAPIError(Exception):
    """Custom exception for Zoom API errors."""
    
    def __init__(self, message: str, status_code: Optional[int] = None, response_data: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data


class ZoomAuthenticator:
    """Handles Zoom API authentication using Server-to-Server OAuth."""
    
    def __init__(self, account_id: str, client_id: str, client_secret: str):
        self.account_id = account_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.access_token = None
        self.token_expires_at = None
        self.base_url = "https://api.zoom.us/v2"
    
    def _get_basic_auth_header(self) -> str:
        """Generate Basic Auth header for OAuth."""
        credentials = f"{self.client_id}:{self.client_secret}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded_credentials}"
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type(requests.RequestException)
    )
    def _request_access_token(self) -> Dict[str, Any]:
        """Request a new access token from Zoom."""
        url = "https://zoom.us/oauth/token"
        
        headers = {
            "Authorization": self._get_basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded"
        }
        
        data = {
            "grant_type": "account_credentials",
            "account_id": self.account_id
        }
        
        try:
            response = requests.post(
                url, 
                headers=headers, 
                data=data, 
                timeout=config.zoom.api_timeout_seconds
            )
            response.raise_for_status()
            
            token_data = response.json()
            logger.debug("Successfully obtained access token from Zoom")
            return token_data
            
        except requests.RequestException as e:
            logger.error(f"Failed to obtain access token: {e}")
            raise ZoomAPIError(f"Failed to authenticate with Zoom: {e}")
    
    def get_access_token(self) -> str:
        """Get a valid access token, refreshing if necessary."""
        if not self.access_token or self._is_token_expired():
            logger.debug("Requesting new access token")
            token_data = self._request_access_token()
            
            self.access_token = token_data["access_token"]
            expires_in = token_data.get("expires_in", 3600)  # Default to 1 hour
            self.token_expires_at = datetime.now() + timedelta(seconds=expires_in - 300)  # 5 min buffer
            
            logger.info("Access token refreshed successfully")
        
        return self.access_token
    
    def _is_token_expired(self) -> bool:
        """Check if the current token is expired."""
        if not self.token_expires_at:
            return True
        return datetime.now() >= self.token_expires_at


class ZoomAPIClient:
    """Zoom API client for managing recordings and users."""
    
    def __init__(self, account_id: str = None, client_id: str = None, client_secret: str = None):
        """Initialize Zoom API client."""
        self.account_id = account_id or config.zoom_account_id
        self.client_id = client_id or config.zoom_client_id
        self.client_secret = client_secret or config.zoom_client_secret
        
        if not all([self.account_id, self.client_id, self.client_secret]):
            raise ZoomAPIError("Missing required Zoom credentials")
        
        self.authenticator = ZoomAuthenticator(self.account_id, self.client_id, self.client_secret)
        self.base_url = "https://api.zoom.us/v2"
    
    def _get_headers(self) -> Dict[str, str]:
        """Get headers with authentication for API requests."""
        return {
            "Authorization": f"Bearer {self.authenticator.get_access_token()}",
            "Content-Type": "application/json"
        }
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.RequestException, ZoomAPIError))
    )
    def _make_request(self, method: str, endpoint: str, params: Optional[Dict] = None, 
                     data: Optional[Dict] = None) -> Dict[str, Any]:
        """Make authenticated request to Zoom API."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = self._get_headers()
        
        try:
            response = requests.request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                json=data,
                timeout=config.zoom.api_timeout_seconds
            )
            
            # Handle rate limiting
            if response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 60))
                logger.warning(f"Rate limited. Waiting {retry_after} seconds")
                time.sleep(retry_after)
                raise ZoomAPIError("Rate limited", response.status_code)
            
            response.raise_for_status()
            return response.json()
            
        except requests.RequestException as e:
            logger.error(f"API request failed: {method} {url} - {e}")
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_data = e.response.json()
                    raise ZoomAPIError(
                        f"Zoom API error: {error_data.get('message', str(e))}",
                        e.response.status_code,
                        error_data
                    )
                except json.JSONDecodeError:
                    pass
            raise ZoomAPIError(f"Request failed: {e}")
    
    def get_users(self, page_size: int = 300) -> List[Dict[str, Any]]:
        """Get all users in the Zoom account."""
        users = []
        next_page_token = None
        
        while True:
            params = {
                "status": "active",
                "page_size": page_size
            }
            
            if next_page_token:
                params["next_page_token"] = next_page_token
            
            logger.debug(f"Fetching users page with params: {params}")
            response = self._make_request("GET", "/users", params=params)
            
            page_users = response.get("users", [])
            users.extend(page_users)
            
            logger.info(f"Retrieved {len(page_users)} users (total: {len(users)})")
            
            next_page_token = response.get("next_page_token")
            if not next_page_token:
                break
        
        logger.info(f"Retrieved {len(users)} total users from Zoom")
        return users
    
    def get_user_recordings(self, user_id: str, from_date: datetime, to_date: datetime, 
                          page_size: int = 300) -> List[Dict[str, Any]]:
        """Get cloud recordings for a specific user within a date range."""
        recordings = []
        next_page_token = None
        
        params = {
            "user_id": user_id,
            "from": from_date.strftime("%Y-%m-%d"),
            "to": to_date.strftime("%Y-%m-%d"),
            "page_size": page_size
        }
        
        while True:
            current_params = params.copy()
            if next_page_token:
                current_params["next_page_token"] = next_page_token
            
            logger.debug(f"Fetching recordings for user {user_id} with params: {current_params}")
            response = self._make_request("GET", f"/users/{user_id}/recordings", params=current_params)
            
            page_recordings = response.get("meetings", [])
            recordings.extend(page_recordings)
            
            logger.debug(f"Retrieved {len(page_recordings)} recordings for user {user_id}")
            
            next_page_token = response.get("next_page_token")
            if not next_page_token:
                break
        
        logger.info(f"Retrieved {len(recordings)} total recordings for user {user_id}")
        return recordings
    
    def get_all_recordings(self, from_date: datetime, to_date: datetime) -> List[Dict[str, Any]]:
        """Get all cloud recordings for all users within a date range."""
        all_recordings = []
        
        # Get all users first
        users = self.get_users()
        
        for user in users:
            user_id = user["id"]
            user_email = user.get("email", "unknown")
            
            try:
                user_recordings = self.get_user_recordings(user_id, from_date, to_date)
                
                # Add user information to each recording
                for recording in user_recordings:
                    recording["host_user_id"] = user_id
                    recording["host_email"] = user_email
                
                all_recordings.extend(user_recordings)
                
            except ZoomAPIError as e:
                logger.error(f"Failed to get recordings for user {user_email}: {e}")
                continue
        
        logger.info(f"Retrieved {len(all_recordings)} total recordings from all users")
        return all_recordings
    
    def get_recording_download_urls(self, meeting_uuid: str) -> List[Dict[str, Any]]:
        """Get download URLs for all files in a recording."""
        # URL encode the meeting UUID
        encoded_uuid = meeting_uuid.replace("/", "%2F").replace("=", "%3D")
        
        logger.debug(f"Getting download URLs for meeting: {meeting_uuid}")
        response = self._make_request("GET", f"/meetings/{encoded_uuid}/recordings")
        
        recording_files = response.get("recording_files", [])
        logger.info(f"Found {len(recording_files)} recording files for meeting {meeting_uuid}")
        
        return recording_files
    
    def enable_recording_sharing(self, meeting_uuid: str) -> bool:
        """Temporarily enable public sharing for a recording to get download URLs."""
        if not config.zoom.enable_public_access_temporarily:
            logger.warning("Public access enabling is disabled in configuration")
            return False
        
        try:
            encoded_uuid = meeting_uuid.replace("/", "%2F").replace("=", "%3D")
            
            # Enable sharing
            sharing_data = {
                "share_url": True,
                "password": ""  # No password for easier access
            }
            
            logger.debug(f"Enabling sharing for recording: {meeting_uuid}")
            self._make_request("PATCH", f"/meetings/{encoded_uuid}/recordings/settings", data=sharing_data)
            
            logger.debug(f"Successfully enabled sharing for recording {meeting_uuid}")
            return True
            
        except ZoomAPIError as e:
            logger.error(f"Failed to enable sharing for recording {meeting_uuid}: {e}")
            return False
    
    def disable_recording_sharing(self, meeting_uuid: str) -> bool:
        """Disable public sharing for a recording after download."""
        try:
            encoded_uuid = meeting_uuid.replace("/", "%2F").replace("=", "%3D")
            
            # Disable sharing
            sharing_data = {
                "share_url": False
            }
            
            logger.debug(f"Disabling sharing for recording: {meeting_uuid}")
            self._make_request("PATCH", f"/meetings/{encoded_uuid}/recordings/settings", data=sharing_data)
            
            logger.debug(f"Successfully disabled sharing for recording {meeting_uuid}")
            return True
            
        except ZoomAPIError as e:
            logger.error(f"Failed to disable sharing for recording {meeting_uuid}: {e}")
            return False
    
    def delete_recording(self, meeting_uuid: str, permanent: bool = False) -> bool:
        """Delete a recording (move to trash or permanently delete)."""
        try:
            encoded_uuid = meeting_uuid.replace("/", "%2F").replace("=", "%3D")
            
            params = {"action": "delete" if permanent else "trash"}
            
            logger.debug(f"Deleting recording {meeting_uuid} (permanent: {permanent})")
            self._make_request("DELETE", f"/meetings/{encoded_uuid}/recordings", params=params)
            
            action = "permanently deleted" if permanent else "moved to trash"
            logger.info(f"Successfully {action} recording {meeting_uuid}")
            return True
            
        except ZoomAPIError as e:
            logger.error(f"Failed to delete recording {meeting_uuid}: {e}")
            return False
    
    def get_meeting_details(self, meeting_id: str) -> Optional[Dict[str, Any]]:
        """Get details for a specific meeting."""
        try:
            logger.debug(f"Getting details for meeting: {meeting_id}")
            response = self._make_request("GET", f"/meetings/{meeting_id}")
            return response
            
        except ZoomAPIError as e:
            logger.error(f"Failed to get meeting details for {meeting_id}: {e}")
            return None