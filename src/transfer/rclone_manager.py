"""rclone wrapper for file transfers between Zoom and Google Drive."""

import hashlib
import logging
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from urllib.parse import urlparse

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ..config import config

logger = logging.getLogger(__name__)


class RcloneError(Exception):
    """Custom exception for rclone operations."""
    
    def __init__(self, message: str, return_code: Optional[int] = None, stderr: Optional[str] = None):
        super().__init__(message)
        self.return_code = return_code
        self.stderr = stderr


class FileTransferManager:
    """Manages file transfers using rclone."""
    
    def __init__(self, temp_dir: Optional[Path] = None, rclone_remote: Optional[str] = None):
        """Initialize file transfer manager."""
        self.temp_dir = temp_dir or config.temp_download_path
        self.rclone_remote = rclone_remote or config.rclone_remote_name
        self.rclone_config = config.rclone.config_file
        
        # Ensure temp directory exists
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        
        # Verify rclone is available
        self._verify_rclone_installation()
        
        # Verify rclone remote configuration
        self._verify_rclone_remote()
    
    def _verify_rclone_installation(self):
        """Verify that rclone is installed and accessible."""
        try:
            result = subprocess.run(
                ["rclone", "version"],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                raise RcloneError("rclone is not properly installed or accessible")
            
            logger.debug(f"rclone version: {result.stdout.split()[1] if result.stdout else 'unknown'}")
            
        except FileNotFoundError:
            raise RcloneError("rclone is not installed or not in PATH")
        except subprocess.TimeoutExpired:
            raise RcloneError("rclone version check timed out")
    
    def _verify_rclone_remote(self):
        """Verify that the configured rclone remote exists."""
        try:
            result = subprocess.run(
                ["rclone", "listremotes"],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                raise RcloneError(f"Failed to list rclone remotes: {result.stderr}")
            
            remotes = result.stdout.strip().split('\n')
            remote_names = [remote.rstrip(':') for remote in remotes if remote]
            
            if self.rclone_remote not in remote_names:
                raise RcloneError(f"rclone remote '{self.rclone_remote}' not found. Available remotes: {remote_names}")
            
            logger.debug(f"rclone remote '{self.rclone_remote}' verified")
            
        except subprocess.TimeoutExpired:
            raise RcloneError("rclone remote verification timed out")
    
    def _run_rclone_command(self, args: List[str], timeout: Optional[int] = None) -> subprocess.CompletedProcess:
        """Run an rclone command with proper error handling."""
        cmd = ["rclone"] + args
        
        # Add common flags
        cmd.extend([
            "--verbose",
            "--stats", "30s",
            "--stats-one-line",
            "--retries", str(config.rclone.retry_attempts)
        ])
        
        # Add bandwidth limit if configured
        if config.rclone.bandwidth_limit != "0":
            cmd.extend(["--bwlimit", config.rclone.bandwidth_limit])
        
        # Add config file if specified
        if config.rclone.config_file != "~/.config/rclone/rclone.conf":
            expanded_config = os.path.expanduser(config.rclone.config_file)
            cmd.extend(["--config", expanded_config])
        
        logger.debug(f"Running rclone command: {' '.join(cmd[:3])}...")  # Don't log full command for security
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout or config.rclone.transfer_timeout_seconds
            )
            
            if result.stderr:
                logger.debug(f"rclone stderr: {result.stderr}")
            
            if result.returncode != 0:
                raise RcloneError(
                    f"rclone command failed with code {result.returncode}",
                    result.returncode,
                    result.stderr
                )
            
            return result
            
        except subprocess.TimeoutExpired as e:
            logger.error(f"rclone command timed out after {timeout} seconds")
            raise RcloneError(f"rclone command timed out after {timeout} seconds")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.RequestException, RcloneError))
    )
    def download_file_from_url(self, url: str, local_path: Path, 
                              expected_size: Optional[int] = None) -> Tuple[bool, Dict[str, Any]]:
        """
        Download a file from URL to local path.
        
        Returns:
            Tuple of (success, file_info)
        """
        try:
            logger.info(f"Downloading file to {local_path}")
            
            # Ensure parent directory exists
            local_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Use requests for download with streaming
            response = requests.get(url, stream=True, timeout=config.zoom.download_timeout_seconds)
            response.raise_for_status()
            
            # Get file size from headers
            content_length = response.headers.get('content-length')
            if content_length:
                file_size = int(content_length)
                if expected_size and file_size != expected_size:
                    logger.warning(f"File size mismatch: expected {expected_size}, got {file_size}")
            else:
                file_size = 0
            
            # Download with progress tracking
            downloaded_size = 0
            hash_md5 = hashlib.md5()
            
            with open(local_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        hash_md5.update(chunk)
                        downloaded_size += len(chunk)
                        
                        # Log progress periodically
                        if downloaded_size % (10 * 1024 * 1024) == 0:  # Every 10MB
                            logger.debug(f"Downloaded {downloaded_size / (1024*1024):.1f} MB")
            
            # Verify download
            actual_size = local_path.stat().st_size
            md5_hash = hash_md5.hexdigest()
            
            if expected_size and actual_size != expected_size:
                logger.error(f"Downloaded file size mismatch: expected {expected_size}, got {actual_size}")
                return False, {}
            
            file_info = {
                "local_path": str(local_path),
                "size_bytes": actual_size,
                "md5_hash": md5_hash,
                "download_time": time.time()
            }
            
            logger.info(f"Successfully downloaded {actual_size / (1024*1024):.1f} MB to {local_path}")
            return True, file_info
            
        except Exception as e:
            logger.error(f"Failed to download file from {url}: {e}")
            # Clean up partial download
            if local_path.exists():
                try:
                    local_path.unlink()
                except:
                    pass
            return False, {}
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type(RcloneError)
    )
    def upload_file_to_gdrive(self, local_path: Path, remote_path: str,
                             verify: bool = True) -> Tuple[bool, Dict[str, Any]]:
        """
        Upload a file to Google Drive using rclone.
        
        Args:
            local_path: Local file path
            remote_path: Remote path in format "folder_id/filename"
            verify: Whether to verify the upload
            
        Returns:
            Tuple of (success, upload_info)
        """
        try:
            if not local_path.exists():
                logger.error(f"Local file {local_path} does not exist")
                return False, {}
            
            # Get local file info
            local_size = local_path.stat().st_size
            local_hash = self._calculate_md5(local_path)
            
            # Construct rclone remote path
            full_remote_path = f"{self.rclone_remote}:{remote_path}"
            
            logger.info(f"Uploading {local_size / (1024*1024):.1f} MB to {remote_path}")
            
            # Prepare rclone copy command
            args = [
                "copy",
                str(local_path),
                full_remote_path,
                "--progress"
            ]
            
            # Add verification flags if enabled
            if verify and config.rclone.check_first:
                args.extend(["--checksum"])
            
            # Run upload
            start_time = time.time()
            result = self._run_rclone_command(args)
            upload_time = time.time() - start_time
            
            upload_info = {
                "local_path": str(local_path),
                "remote_path": remote_path,
                "size_bytes": local_size,
                "local_md5": local_hash,
                "upload_time_seconds": upload_time,
                "upload_speed_mbps": (local_size / (1024*1024)) / upload_time if upload_time > 0 else 0
            }
            
            # Verify upload if requested
            if verify:
                verify_success, verify_info = self._verify_upload(local_path, remote_path)
                upload_info.update(verify_info)
                
                if not verify_success:
                    logger.error(f"Upload verification failed for {remote_path}")
                    return False, upload_info
            
            logger.info(f"Successfully uploaded {local_size / (1024*1024):.1f} MB in {upload_time:.1f}s")
            return True, upload_info
            
        except Exception as e:
            logger.error(f"Failed to upload {local_path} to {remote_path}: {e}")
            return False, {"error": str(e)}
    
    def _verify_upload(self, local_path: Path, remote_path: str) -> Tuple[bool, Dict[str, Any]]:
        """Verify that an uploaded file matches the local file."""
        try:
            full_remote_path = f"{self.rclone_remote}:{remote_path}"
            
            # Check file existence and get info
            args = ["lsjson", full_remote_path]
            result = self._run_rclone_command(args, timeout=60)
            
            if not result.stdout.strip():
                logger.error(f"Remote file {remote_path} not found")
                return False, {"verification_error": "Remote file not found"}
            
            # Parse JSON output
            import json
            try:
                file_info = json.loads(result.stdout.strip())
                if isinstance(file_info, list) and len(file_info) > 0:
                    file_info = file_info[0]
                
                remote_size = file_info.get("Size", 0)
                remote_hash = file_info.get("Hashes", {}).get("MD5", "")
                
            except (json.JSONDecodeError, KeyError) as e:
                logger.error(f"Failed to parse rclone output: {e}")
                return False, {"verification_error": "Failed to parse remote file info"}
            
            # Get local file info
            local_size = local_path.stat().st_size
            local_hash = self._calculate_md5(local_path)
            
            # Compare sizes
            if local_size != remote_size:
                logger.error(f"Size mismatch: local {local_size} vs remote {remote_size}")
                return False, {
                    "verification_error": "Size mismatch",
                    "local_size": local_size,
                    "remote_size": remote_size
                }
            
            # Compare hashes if available
            if remote_hash and local_hash:
                if local_hash.lower() != remote_hash.lower():
                    logger.error(f"Hash mismatch: local {local_hash} vs remote {remote_hash}")
                    return False, {
                        "verification_error": "Hash mismatch",
                        "local_hash": local_hash,
                        "remote_hash": remote_hash
                    }
            
            logger.debug(f"Upload verification successful for {remote_path}")
            return True, {
                "remote_size": remote_size,
                "remote_hash": remote_hash,
                "verification_passed": True
            }
            
        except Exception as e:
            logger.error(f"Upload verification failed: {e}")
            return False, {"verification_error": str(e)}
    
    def _calculate_md5(self, file_path: Path) -> str:
        """Calculate MD5 hash of a file."""
        hash_md5 = hashlib.md5()
        try:
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except Exception as e:
            logger.error(f"Failed to calculate MD5 for {file_path}: {e}")
            return ""
    
    def cleanup_temp_files(self, file_paths: List[Path]) -> int:
        """Clean up temporary files."""
        cleaned_count = 0
        
        for file_path in file_paths:
            try:
                if file_path.exists():
                    file_path.unlink()
                    cleaned_count += 1
                    logger.debug(f"Cleaned up temp file: {file_path}")
            except Exception as e:
                logger.error(f"Failed to cleanup temp file {file_path}: {e}")
        
        return cleaned_count
    
    def get_temp_file_path(self, filename: str, create_subdirs: bool = True) -> Path:
        """Get a temporary file path."""
        if create_subdirs:
            # Create subdirectory based on current timestamp for organization
            subdir = self.temp_dir / time.strftime("%Y%m%d_%H")
            subdir.mkdir(parents=True, exist_ok=True)
            return subdir / filename
        else:
            return self.temp_dir / filename
    
    def check_disk_space(self, required_bytes: int) -> bool:
        """Check if there's enough disk space for download."""
        try:
            stat = os.statvfs(self.temp_dir)
            available_bytes = stat.f_bavail * stat.f_frsize
            
            # Add 10% buffer
            required_with_buffer = required_bytes * 1.1
            
            if available_bytes < required_with_buffer:
                logger.error(f"Insufficient disk space: need {required_with_buffer / (1024**3):.2f} GB, "
                           f"available {available_bytes / (1024**3):.2f} GB")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to check disk space: {e}")
            return True  # Assume OK if we can't check
    
    def list_remote_files(self, remote_path: str) -> List[Dict[str, Any]]:
        """List files in a remote directory."""
        try:
            full_remote_path = f"{self.rclone_remote}:{remote_path}"
            args = ["lsjson", full_remote_path]
            
            result = self._run_rclone_command(args, timeout=60)
            
            if not result.stdout.strip():
                return []
            
            import json
            files = json.loads(result.stdout.strip())
            
            return files if isinstance(files, list) else []
            
        except Exception as e:
            logger.error(f"Failed to list remote files in {remote_path}: {e}")
            return []
    
    def delete_remote_file(self, remote_path: str) -> bool:
        """Delete a file from the remote."""
        try:
            full_remote_path = f"{self.rclone_remote}:{remote_path}"
            args = ["delete", full_remote_path]
            
            self._run_rclone_command(args, timeout=300)
            logger.debug(f"Deleted remote file: {remote_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete remote file {remote_path}: {e}")
            return False