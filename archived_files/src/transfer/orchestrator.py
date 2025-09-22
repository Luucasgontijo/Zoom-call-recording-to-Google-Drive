"""File transfer orchestrator for managing the complete transfer workflow."""

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

from .rclone_manager import FileTransferManager, RcloneError
from ..config import config
from ..database import file_repo, recording_repo, RecordingStatus
from ..gdrive import GoogleDriveFolderManager

logger = logging.getLogger(__name__)


class TransferOrchestrator:
    """Orchestrates the complete file transfer workflow."""
    
    def __init__(self, transfer_manager: Optional[FileTransferManager] = None,
                 folder_manager: Optional[GoogleDriveFolderManager] = None):
        """Initialize transfer orchestrator."""
        self.transfer_manager = transfer_manager or FileTransferManager()
        self.folder_manager = folder_manager or GoogleDriveFolderManager()
    
    def process_recording_files(self, recording_data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """
        Process all files for a recording (download, upload, verify).
        
        Args:
            recording_data: Dictionary containing 'recording' and 'files' keys
            
        Returns:
            Tuple of (success, results)
        """
        recording = recording_data["recording"]
        files = recording_data["files"]
        
        logger.info(f"Processing {len(files)} files for recording {recording.meeting_uuid}")
        
        # Update recording status
        recording_repo.update_recording_status(recording.id, RecordingStatus.DOWNLOADING)
        
        results = {
            "recording_uuid": recording.meeting_uuid,
            "total_files": len(files),
            "processed_files": 0,
            "successful_files": 0,
            "failed_files": 0,
            "total_bytes": 0,
            "file_results": [],
            "errors": []
        }
        
        try:
            # Get folder structure for this recording
            folder_info = self.folder_manager.get_folder_structure_for_recording(recording.id)
            
            # Process each file
            temp_files_to_cleanup = []
            
            for file_obj in files:
                file_result = self._process_single_file(file_obj, recording, folder_info)
                results["file_results"].append(file_result)
                results["processed_files"] += 1
                
                if file_result["success"]:
                    results["successful_files"] += 1
                    results["total_bytes"] += file_result.get("size_bytes", 0)
                else:
                    results["failed_files"] += 1
                    results["errors"].append(file_result.get("error", "Unknown error"))
                
                # Track temp files for cleanup
                if file_result.get("temp_file_path"):
                    temp_files_to_cleanup.append(Path(file_result["temp_file_path"]))
            
            # Cleanup temporary files
            if temp_files_to_cleanup:
                cleaned_count = self.transfer_manager.cleanup_temp_files(temp_files_to_cleanup)
                logger.debug(f"Cleaned up {cleaned_count} temporary files")
            
            # Update recording status based on results
            if results["failed_files"] == 0:
                recording_repo.update_recording_status(recording.id, RecordingStatus.COMPLETED)
                logger.info(f"Successfully processed all files for recording {recording.meeting_uuid}")
                return True, results
            elif results["successful_files"] > 0:
                recording_repo.update_recording_status(
                    recording.id, 
                    RecordingStatus.FAILED,
                    f"Partial success: {results['successful_files']}/{results['total_files']} files"
                )
                logger.warning(f"Partial success for recording {recording.meeting_uuid}: "
                             f"{results['successful_files']}/{results['total_files']} files")
                return False, results
            else:
                recording_repo.update_recording_status(
                    recording.id,
                    RecordingStatus.FAILED,
                    "All file transfers failed"
                )
                logger.error(f"All file transfers failed for recording {recording.meeting_uuid}")
                return False, results
                
        except Exception as e:
            logger.error(f"Failed to process recording {recording.meeting_uuid}: {e}")
            recording_repo.update_recording_status(
                recording.id,
                RecordingStatus.FAILED,
                f"Processing error: {str(e)}"
            )
            results["errors"].append(str(e))
            return False, results
    
    def _process_single_file(self, file_obj, recording, folder_info: Dict[str, Any]) -> Dict[str, Any]:
        """Process a single recording file."""
        file_result = {
            "file_id": file_obj.id,
            "zoom_file_id": file_obj.zoom_file_id,
            "file_type": file_obj.file_type,
            "success": False,
            "error": None,
            "download_time": 0,
            "upload_time": 0,
            "size_bytes": 0,
            "temp_file_path": None
        }
        
        try:
            logger.info(f"Processing file {file_obj.zoom_file_id} ({file_obj.file_type})")
            
            # Check if we have a download URL
            if not file_obj.download_url:
                raise Exception("No download URL available")
            
            # Check disk space
            if file_obj.file_size_bytes > 0:
                if not self.transfer_manager.check_disk_space(file_obj.file_size_bytes):
                    raise Exception("Insufficient disk space")
            
            # Generate file name
            file_name = self.folder_manager.generate_file_name(
                recording.topic or "Untitled",
                recording.start_time,
                file_obj.file_type,
                recording.meeting_id,
                file_obj.file_extension
            )
            
            # Get temporary file path
            temp_file_path = self.transfer_manager.get_temp_file_path(
                f"{file_obj.zoom_file_id}_{file_name}"
            )
            file_result["temp_file_path"] = str(temp_file_path)
            
            # Update file status to downloading
            file_repo.update_file_status(file_obj.id, "download_status", "downloading")
            
            # Download file
            download_start = time.time()
            download_success, download_info = self.transfer_manager.download_file_from_url(
                file_obj.download_url,
                temp_file_path,
                file_obj.file_size_bytes
            )
            download_time = time.time() - download_start
            file_result["download_time"] = download_time
            
            if not download_success:
                file_repo.update_file_status(file_obj.id, "download_status", "failed", "Download failed")
                raise Exception("File download failed")
            
            # Update download status and info
            file_repo.update_file_status(file_obj.id, "download_status", "completed")
            file_repo.create_or_update_file({
                "id": file_obj.id,
                "zoom_file_id": file_obj.zoom_file_id,
                "recording_id": file_obj.recording_id,
                "local_file_path": str(temp_file_path),
                "local_file_size_bytes": download_info.get("size_bytes", 0),
                "local_file_checksum": download_info.get("md5_hash", ""),
                "download_completed_at": datetime.now()
            })
            
            file_result["size_bytes"] = download_info.get("size_bytes", 0)
            
            # Update file status to uploading
            file_repo.update_file_status(file_obj.id, "upload_status", "uploading")
            
            # Construct Google Drive path
            # Format: folder_id/filename
            gdrive_path = f"{folder_info['meeting_folder_id']}/{file_name}"
            
            # Upload file
            upload_start = time.time()
            upload_success, upload_info = self.transfer_manager.upload_file_to_gdrive(
                temp_file_path,
                gdrive_path,
                verify=True
            )
            upload_time = time.time() - upload_start
            file_result["upload_time"] = upload_time
            
            if not upload_success:
                file_repo.update_file_status(file_obj.id, "upload_status", "failed", "Upload failed")
                raise Exception(f"File upload failed: {upload_info.get('error', 'Unknown error')}")
            
            # Update upload status and info
            file_repo.update_file_status(file_obj.id, "upload_status", "completed")
            file_repo.create_or_update_file({
                "id": file_obj.id,
                "zoom_file_id": file_obj.zoom_file_id,
                "recording_id": file_obj.recording_id,
                "gdrive_file_name": file_name,
                "gdrive_file_path": f"{folder_info['meeting_folder_path']}/{file_name}",
                "gdrive_file_size_bytes": upload_info.get("size_bytes", 0),
                "gdrive_file_checksum": upload_info.get("remote_hash", ""),
                "upload_completed_at": datetime.now()
            })
            
            # Mark verification as completed if upload verification passed
            if upload_info.get("verification_passed", False):
                file_repo.update_file_status(file_obj.id, "verification_status", "completed")
                file_repo.create_or_update_file({
                    "id": file_obj.id,
                    "zoom_file_id": file_obj.zoom_file_id,
                    "recording_id": file_obj.recording_id,
                    "verification_completed_at": datetime.now()
                })
            else:
                file_repo.update_file_status(file_obj.id, "verification_status", "failed", "Verification failed")
                raise Exception("File verification failed")
            
            file_result["success"] = True
            logger.info(f"Successfully processed file {file_obj.zoom_file_id}")
            
        except Exception as e:
            error_msg = str(e)
            file_result["error"] = error_msg
            logger.error(f"Failed to process file {file_obj.zoom_file_id}: {error_msg}")
            
            # Update file status with error
            if "download" in error_msg.lower():
                file_repo.update_file_status(file_obj.id, "download_status", "failed", error_msg)
            elif "upload" in error_msg.lower():
                file_repo.update_file_status(file_obj.id, "upload_status", "failed", error_msg)
            else:
                file_repo.update_file_status(file_obj.id, "verification_status", "failed", error_msg)
        
        return file_result
    
    def get_transfer_statistics(self) -> Dict[str, Any]:
        """Get transfer statistics."""
        try:
            from ..database.operations import db_manager
            from ..database.models import RecordingFile
            
            with db_manager.get_session() as session:
                # Get file counts by status
                total_files = session.query(RecordingFile).count()
                
                download_completed = session.query(RecordingFile).filter(
                    RecordingFile.download_status == "completed"
                ).count()
                
                upload_completed = session.query(RecordingFile).filter(
                    RecordingFile.upload_status == "completed"
                ).count()
                
                verification_completed = session.query(RecordingFile).filter(
                    RecordingFile.verification_status == "completed"
                ).count()
                
                # Get total bytes transferred
                total_bytes_result = session.query(
                    session.query(RecordingFile.gdrive_file_size_bytes).filter(
                        RecordingFile.gdrive_file_size_bytes.isnot(None)
                    ).statement.c.gdrive_file_size_bytes
                ).all()
                
                total_bytes = sum(size[0] for size in total_bytes_result if size[0])
                
                return {
                    "total_files": total_files,
                    "download_completed": download_completed,
                    "upload_completed": upload_completed,
                    "verification_completed": verification_completed,
                    "total_bytes_transferred": total_bytes,
                    "total_gb_transferred": round(total_bytes / (1024**3), 2)
                }
                
        except Exception as e:
            logger.error(f"Failed to get transfer statistics: {e}")
            return {}
    
    def retry_failed_transfers(self, max_retries: int = 3) -> Dict[str, Any]:
        """Retry failed file transfers."""
        try:
            from ..database.operations import db_manager
            from ..database.models import RecordingFile, Recording
            
            results = {
                "retried_files": 0,
                "successful_retries": 0,
                "failed_retries": 0
            }
            
            with db_manager.get_session() as session:
                # Find files that failed and haven't exceeded retry limit
                failed_files = session.query(RecordingFile).join(Recording).filter(
                    RecordingFile.retry_count < max_retries,
                    RecordingFile.download_status == "failed"
                ).all()
                
                for file_obj in failed_files:
                    recording = session.query(Recording).filter(
                        Recording.id == file_obj.recording_id
                    ).first()
                    
                    if recording:
                        # Get folder info
                        folder_info = self.folder_manager.get_folder_structure_for_recording(recording.id)
                        
                        # Retry the file
                        file_result = self._process_single_file(file_obj, recording, folder_info)
                        results["retried_files"] += 1
                        
                        if file_result["success"]:
                            results["successful_retries"] += 1
                        else:
                            results["failed_retries"] += 1
                
                logger.info(f"Retry completed: {results['successful_retries']}/{results['retried_files']} successful")
                return results
                
        except Exception as e:
            logger.error(f"Failed to retry transfers: {e}")
            return {"error": str(e)}
    
    def cleanup_old_temp_files(self, days_old: int = 7) -> int:
        """Clean up temporary files older than specified days."""
        try:
            import time
            from pathlib import Path
            
            cutoff_time = time.time() - (days_old * 24 * 60 * 60)
            cleaned_count = 0
            
            for temp_file in self.transfer_manager.temp_dir.rglob("*"):
                if temp_file.is_file():
                    try:
                        if temp_file.stat().st_mtime < cutoff_time:
                            temp_file.unlink()
                            cleaned_count += 1
                    except Exception as e:
                        logger.warning(f"Failed to cleanup temp file {temp_file}: {e}")
            
            logger.info(f"Cleaned up {cleaned_count} old temporary files")
            return cleaned_count
            
        except Exception as e:
            logger.error(f"Failed to cleanup old temp files: {e}")
            return 0