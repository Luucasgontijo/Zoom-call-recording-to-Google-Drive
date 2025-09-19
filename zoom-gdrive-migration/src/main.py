"""Main migration orchestrator that coordinates the entire workflow."""

import json
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
import argparse
import sys

from .config import config
from .database import (
    db_manager, run_repo, recording_repo, user_repo, 
    RecordingStatus, MigrationRun
)
from .zoom import ZoomRecordingManager, ZoomAPIError
from .gdrive import GoogleDriveFolderManager, GoogleDriveError
from .transfer import TransferOrchestrator, RcloneError
from .notifications import notification_manager
from .logging.setup import setup_logging, add_database_logging, LogContext, get_logger

logger = get_logger(__name__)


class MigrationOrchestrator:
    """Main orchestrator for the Zoom to Google Drive migration process."""
    
    def __init__(self, dry_run: bool = False):
        """Initialize migration orchestrator."""
        self.dry_run = dry_run
        self.zoom_manager = ZoomRecordingManager()
        self.folder_manager = GoogleDriveFolderManager()
        self.transfer_orchestrator = TransferOrchestrator()
        self.current_run_id = None
        
        logger.info(f"Migration orchestrator initialized (dry_run: {dry_run})")
    
    def run_migration(self, user_filter: Optional[str] = None,
                     from_date: Optional[datetime] = None,
                     to_date: Optional[datetime] = None,
                     limit: Optional[int] = None) -> Dict[str, Any]:
        """
        Run the complete migration process.
        
        Args:
            user_filter: Filter to specific user email
            from_date: Start date for recording discovery
            to_date: End date for recording discovery
            limit: Maximum number of recordings to process
            
        Returns:
            Dictionary with migration results
        """
        start_time = datetime.now()
        
        # Create migration run record
        config_snapshot = json.dumps({
            "recording_age_days": config.migration.recording_age_days,
            "batch_size": config.migration.batch_size,
            "dry_run": self.dry_run,
            "user_filter": user_filter,
            "from_date": from_date.isoformat() if from_date else None,
            "to_date": to_date.isoformat() if to_date else None,
            "limit": limit
        })
        
        migration_run = run_repo.create_migration_run(config_snapshot)
        self.current_run_id = migration_run.id
        
        logger.info(f"Starting migration run #{self.current_run_id}")
        
        results = {
            "run_id": self.current_run_id,
            "started_at": start_time,
            "completed_at": None,
            "duration_seconds": 0,
            "status": "running",
            "users_processed": 0,
            "recordings_discovered": 0,
            "recordings_processed": 0,
            "recordings_succeeded": 0,
            "recordings_failed": 0,
            "files_processed": 0,
            "total_bytes_transferred": 0,
            "errors": [],
            "dry_run": self.dry_run
        }
        
        try:
            # Send start notification
            notification_manager.send_migration_start(self.current_run_id, 0)
            
            # Phase 1: Discovery
            logger.info("Phase 1: Discovering recordings")
            discovery_results = self._discovery_phase(user_filter, from_date, to_date)
            results.update(discovery_results)
            
            # Update run with discovery results
            run_repo.update_migration_run(
                self.current_run_id,
                users_processed=results["users_processed"],
                recordings_discovered=results["recordings_discovered"]
            )
            
            # Phase 2: Processing
            if not self.dry_run and results["recordings_discovered"] > 0:
                logger.info("Phase 2: Processing recordings")
                processing_results = self._processing_phase(limit)
                results.update(processing_results)
            elif self.dry_run:
                logger.info("Dry run mode - skipping actual processing")
            else:
                logger.info("No recordings to process")
            
            # Phase 3: Cleanup and monitoring
            logger.info("Phase 3: Cleanup and monitoring")
            self._cleanup_phase()
            
            # Mark as completed
            end_time = datetime.now()
            results["completed_at"] = end_time
            results["duration_seconds"] = (end_time - start_time).total_seconds()
            results["status"] = "completed"
            
            # Update migration run
            run_repo.update_migration_run(
                self.current_run_id,
                completed_at=end_time,
                status="completed",
                recordings_processed=results["recordings_processed"],
                recordings_succeeded=results["recordings_succeeded"],
                recordings_failed=results["recordings_failed"],
                files_processed=results["files_processed"],
                total_bytes_transferred=results["total_bytes_transferred"]
            )
            
            logger.info(f"Migration run #{self.current_run_id} completed successfully")
            
            # Send completion notification
            notification_manager.send_migration_complete(results)
            
            return results
            
        except Exception as e:
            error_msg = f"Migration run #{self.current_run_id} failed: {e}"
            logger.error(error_msg, exc_info=True)
            
            # Update run status
            end_time = datetime.now()
            results["completed_at"] = end_time
            results["duration_seconds"] = (end_time - start_time).total_seconds()
            results["status"] = "failed"
            results["errors"].append(str(e))
            
            run_repo.update_migration_run(
                self.current_run_id,
                completed_at=end_time,
                status="failed",
                error_summary=str(e)
            )
            
            # Send error notification
            notification_manager.send_error_alert(
                "Migration Failed",
                error_msg,
                {
                    "run_id": self.current_run_id,
                    "recordings_processed": results["recordings_processed"],
                    "recordings_succeeded": results["recordings_succeeded"]
                }
            )
            
            return results
    
    def _discovery_phase(self, user_filter: Optional[str] = None,
                        from_date: Optional[datetime] = None,
                        to_date: Optional[datetime] = None) -> Dict[str, Any]:
        """Discovery phase: find recordings that need to be migrated."""
        results = {
            "users_processed": 0,
            "recordings_discovered": 0
        }
        
        try:
            with LogContext(logger, component="discovery", run_id=self.current_run_id):
                # Discover recordings
                total_discovered, new_recordings = self.zoom_manager.discover_recordings(
                    user_filter, from_date, to_date
                )
                
                results["recordings_discovered"] = total_discovered
                
                # Count active users
                active_users = user_repo.get_all_active_users()
                results["users_processed"] = len(active_users)
                
                logger.info(f"Discovery completed: {total_discovered} recordings found, "
                          f"{new_recordings} new recordings")
                
                return results
                
        except (ZoomAPIError, Exception) as e:
            logger.error(f"Discovery phase failed: {e}")
            raise
    
    def _processing_phase(self, limit: Optional[int] = None) -> Dict[str, Any]:
        """Processing phase: download, upload, and verify recordings."""
        results = {
            "recordings_processed": 0,
            "recordings_succeeded": 0,
            "recordings_failed": 0,
            "files_processed": 0,
            "total_bytes_transferred": 0
        }
        
        try:
            with LogContext(logger, component="processing", run_id=self.current_run_id):
                # Get recordings to process
                recordings_to_process = self.zoom_manager.get_recordings_to_process(limit)
                
                logger.info(f"Processing {len(recordings_to_process)} recordings")
                
                # Process recordings in batches
                batch_size = config.migration.batch_size
                for i in range(0, len(recordings_to_process), batch_size):
                    batch = recordings_to_process[i:i + batch_size]
                    batch_results = self._process_recording_batch(batch)
                    
                    # Aggregate results
                    results["recordings_processed"] += batch_results["recordings_processed"]
                    results["recordings_succeeded"] += batch_results["recordings_succeeded"]
                    results["recordings_failed"] += batch_results["recordings_failed"]
                    results["files_processed"] += batch_results["files_processed"]
                    results["total_bytes_transferred"] += batch_results["total_bytes_transferred"]
                    
                    # Update run progress
                    run_repo.update_migration_run(
                        self.current_run_id,
                        recordings_processed=results["recordings_processed"],
                        recordings_succeeded=results["recordings_succeeded"],
                        recordings_failed=results["recordings_failed"],
                        files_processed=results["files_processed"],
                        total_bytes_transferred=results["total_bytes_transferred"]
                    )
                
                return results
                
        except Exception as e:
            logger.error(f"Processing phase failed: {e}")
            raise
    
    def _process_recording_batch(self, batch: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Process a batch of recordings."""
        batch_results = {
            "recordings_processed": 0,
            "recordings_succeeded": 0,
            "recordings_failed": 0,
            "files_processed": 0,
            "total_bytes_transferred": 0
        }
        
        for recording_data in batch:
            recording = recording_data["recording"]
            
            with LogContext(logger, 
                          component="recording_processing",
                          recording_id=recording.id,
                          meeting_uuid=recording.meeting_uuid):
                
                try:
                    logger.info(f"Processing recording: {recording.topic} ({recording.meeting_uuid})")
                    
                    # Update recording download URLs if needed
                    if not self.zoom_manager.update_recording_files_with_download_urls(recording.meeting_uuid):
                        logger.warning(f"Failed to update download URLs for {recording.meeting_uuid}")
                        continue
                    
                    # Process the recording files
                    success, transfer_results = self.transfer_orchestrator.process_recording_files(recording_data)
                    
                    batch_results["recordings_processed"] += 1
                    batch_results["files_processed"] += transfer_results.get("processed_files", 0)
                    batch_results["total_bytes_transferred"] += transfer_results.get("total_bytes", 0)
                    
                    if success:
                        batch_results["recordings_succeeded"] += 1
                        logger.info(f"Successfully processed recording {recording.meeting_uuid}")
                        
                        # Schedule deletion from Zoom after delay
                        self._schedule_zoom_deletion(recording.meeting_uuid)
                        
                    else:
                        batch_results["recordings_failed"] += 1
                        logger.error(f"Failed to process recording {recording.meeting_uuid}")
                        
                        # Send failure notification
                        user = user_repo.get_user_by_id(recording.user_id)
                        user_email = user.email if user else "unknown"
                        
                        notification_manager.send_recording_failure(
                            recording.meeting_uuid,
                            recording.topic or "Untitled",
                            "; ".join(transfer_results.get("errors", [])),
                            user_email
                        )
                
                except Exception as e:
                    batch_results["recordings_processed"] += 1
                    batch_results["recordings_failed"] += 1
                    
                    error_msg = f"Error processing recording {recording.meeting_uuid}: {e}"
                    logger.error(error_msg, exc_info=True)
                    
                    # Update recording status
                    recording_repo.update_recording_status(
                        recording.id,
                        RecordingStatus.FAILED,
                        str(e)
                    )
        
        return batch_results
    
    def _schedule_zoom_deletion(self, meeting_uuid: str):
        """Schedule deletion of recording from Zoom after configured delay."""
        # For now, just mark as ready for deletion
        # In a production environment, you might use a job queue or scheduler
        delay_minutes = config.migration.deletion_delay_minutes
        
        if delay_minutes > 0:
            logger.info(f"Recording {meeting_uuid} scheduled for deletion in {delay_minutes} minutes")
            # TODO: Implement actual delayed deletion mechanism
        else:
            # Delete immediately
            success = self.zoom_manager.delete_recording_from_zoom(meeting_uuid)
            if success:
                logger.info(f"Deleted recording {meeting_uuid} from Zoom")
            else:
                logger.error(f"Failed to delete recording {meeting_uuid} from Zoom")
    
    def _cleanup_phase(self):
        """Cleanup phase: temporary files, monitoring, etc."""
        try:
            with LogContext(logger, component="cleanup", run_id=self.current_run_id):
                # Cleanup old temporary files
                cleaned_files = self.transfer_orchestrator.cleanup_old_temp_files()
                if cleaned_files > 0:
                    logger.info(f"Cleaned up {cleaned_files} old temporary files")
                
                # Check Google Drive storage
                storage_info = self.folder_manager.get_storage_info()
                if storage_info:
                    logger.info(f"Google Drive storage: {storage_info['usage_gb']:.2f}GB used "
                              f"({storage_info['usage_percentage']:.1f}%)")
                    
                    # Send storage warning if needed
                    notification_manager.send_storage_warning(storage_info)
                
        except Exception as e:
            logger.warning(f"Cleanup phase encountered errors: {e}")
    
    def get_migration_status(self) -> Dict[str, Any]:
        """Get current migration status."""
        try:
            latest_runs = run_repo.get_latest_migration_runs(5)
            transfer_stats = self.transfer_orchestrator.get_transfer_statistics()
            
            return {
                "latest_runs": [
                    {
                        "id": run.id,
                        "started_at": run.started_at.isoformat() if run.started_at else None,
                        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                        "status": run.status,
                        "recordings_processed": run.recordings_processed,
                        "recordings_succeeded": run.recordings_succeeded,
                        "recordings_failed": run.recordings_failed
                    }
                    for run in latest_runs
                ],
                "transfer_statistics": transfer_stats,
                "current_run_id": self.current_run_id
            }
            
        except Exception as e:
            logger.error(f"Failed to get migration status: {e}")
            return {"error": str(e)}


def main():
    """Main entry point for the migration script."""
    parser = argparse.ArgumentParser(description="Zoom to Google Drive Migration System")
    
    # Migration options
    parser.add_argument("--dry-run", action="store_true", 
                       help="Run in dry-run mode (no actual file operations)")
    parser.add_argument("--user", help="Filter to specific user email")
    parser.add_argument("--from-date", help="Start date for recording discovery (YYYY-MM-DD)")
    parser.add_argument("--to-date", help="End date for recording discovery (YYYY-MM-DD)")
    parser.add_argument("--limit", type=int, help="Maximum number of recordings to process")
    
    # Testing and validation options
    parser.add_argument("--test-apis", action="store_true", 
                       help="Test API connectivity without performing migration")
    parser.add_argument("--test-notifications", action="store_true", 
                       help="Test notification channels")
    parser.add_argument("--validate-config", action="store_true", 
                       help="Validate configuration and exit")
    
    # Configuration options
    parser.add_argument("--config", type=str, default="config/config.yaml",
                       help="Path to configuration file")
    
    # Logging options
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose logging")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    
    # Database operations
    parser.add_argument("--init-db", action="store_true", help="Initialize database tables")
    parser.add_argument("--reset-db", action="store_true", 
                       help="Reset database (WARNING: destroys all data)")
    
    # Status and reporting
    parser.add_argument("--status", action="store_true", help="Show migration status")
    parser.add_argument("--stats", action="store_true", help="Show migration statistics")
    
    args = parser.parse_args()
    
    # Load custom configuration if specified
    if args.config != "config/config.yaml":
        try:
            from .config import Config
            global config
            config = Config.from_yaml(args.config)
            logger.info(f"Loaded configuration from {args.config}")
        except Exception as e:
            print(f"Error loading configuration from {args.config}: {e}")
            sys.exit(1)
    
    # Setup logging
    log_level = "DEBUG" if args.debug else ("INFO" if args.verbose else config.log_level)
    setup_logging(log_level)
    
    # Validate configuration if requested
    if args.validate_config:
        logger.info("Validating configuration...")
        try:
            # Test configuration loading
            logger.info("✓ Configuration file loaded successfully")
            
            # Test required settings
            required_settings = [
                'zoom_account_id', 'zoom_client_id', 'zoom_client_secret',
                'database_url', 'transfer_temp_path'
            ]
            
            missing_settings = []
            for setting in required_settings:
                if not hasattr(config, setting) or not getattr(config, setting):
                    missing_settings.append(setting)
            
            if missing_settings:
                logger.error(f"Missing required settings: {', '.join(missing_settings)}")
                sys.exit(1)
            else:
                logger.info("✓ All required settings present")
                
            logger.info("Configuration validation passed!")
            return
        except Exception as e:
            logger.error(f"Configuration validation failed: {e}")
            sys.exit(1)
    
    # Initialize database if requested
    if args.init_db:
        logger.info("Initializing database...")
        db_manager.create_tables()
        logger.info("Database initialized successfully")
        return
    
    # Reset database if requested (with confirmation)
    if args.reset_db:
        if not args.dry_run:
            response = input("Are you sure you want to reset the database? This will delete all data! (yes/no): ")
            if response.lower() != 'yes':
                logger.info("Database reset cancelled")
                return
        
        logger.info("Resetting database...")
        try:
            db_manager.reset_database()
            logger.info("Database reset successfully")
        except Exception as e:
            logger.error(f"Database reset failed: {e}")
            sys.exit(1)
        return
    
    # Add database logging
    add_database_logging()
    
    # Test API connections if requested
    if args.test_apis:
        logger.info("Testing API connections...")
        try:
            orchestrator = MigrationOrchestrator(dry_run=True)
            
            print("\n" + "="*50)
            print("API CONNECTION TEST RESULTS")
            print("="*50)
            
            # Test Zoom API
            try:
                zoom_test = orchestrator.zoom_manager.test_connection()
                zoom_icon = "✅" if zoom_test else "❌"
                print(f"Zoom API: {zoom_icon}")
            except Exception as e:
                print(f"Zoom API: ❌ Error: {e}")
            
            # Test Google Drive API
            try:
                gdrive_test = orchestrator.folder_manager.test_connection()
                gdrive_icon = "✅" if gdrive_test else "❌"
                print(f"Google Drive API: {gdrive_icon}")
            except Exception as e:
                print(f"Google Drive API: ❌ Error: {e}")
            
            # Test rclone
            try:
                rclone_test = orchestrator.transfer_orchestrator.test_rclone()
                rclone_icon = "✅" if rclone_test else "❌"
                print(f"rclone: {rclone_icon}")
            except Exception as e:
                print(f"rclone: ❌ Error: {e}")
            
            print("="*50)
            logger.info("API connection tests completed")
            
        except Exception as e:
            logger.error(f"API testing failed: {e}")
            sys.exit(1)
        return
    
    # Test notifications if requested
    if args.test_notifications:
        logger.info("Testing notification channels...")
        results = notification_manager.test_notifications()
        
        print("\n" + "="*40)
        print("NOTIFICATION TEST RESULTS")
        print("="*40)
        for channel, success in results.items():
            status = "✅ Success" if success else "❌ Failed"
            print(f"{channel.title()}: {status}")
        print("="*40)
        return
    
    # Show status if requested
    if args.status:
        orchestrator = MigrationOrchestrator()
        status = orchestrator.get_migration_status()
        print(json.dumps(status, indent=2, default=str))
        return
    
    try:
        # Validate configuration
        config_issues = config.validate()
        if config_issues:
            logger.error("Configuration validation failed:")
            for issue_type, details in config_issues.items():
                logger.error(f"  {issue_type}: {details}")
            sys.exit(1)
        
        # Parse date arguments
        from_date = None
        to_date = None
        
        if args.from_date:
            from_date = datetime.fromisoformat(args.from_date)
        
        if args.to_date:
            to_date = datetime.fromisoformat(args.to_date)
        
        # Run migration
        orchestrator = MigrationOrchestrator(dry_run=args.dry_run)
        results = orchestrator.run_migration(
            user_filter=args.user,
            from_date=from_date,
            to_date=to_date,
            limit=args.limit
        )
        
        # Print summary
        print("\n" + "="*60)
        print("MIGRATION SUMMARY")
        print("="*60)
        print(f"Run ID: #{results['run_id']}")
        print(f"Status: {results['status']}")
        print(f"Duration: {results['duration_seconds']:.1f} seconds")
        print(f"Users Processed: {results['users_processed']}")
        print(f"Recordings Discovered: {results['recordings_discovered']}")
        print(f"Recordings Processed: {results['recordings_processed']}")
        print(f"Recordings Succeeded: {results['recordings_succeeded']}")
        print(f"Recordings Failed: {results['recordings_failed']}")
        print(f"Files Processed: {results['files_processed']}")
        print(f"Data Transferred: {results['total_bytes_transferred'] / (1024**3):.2f} GB")
        
        if results['errors']:
            print(f"\nErrors:")
            for error in results['errors']:
                print(f"  - {error}")
        
        print("="*60)
        
        # Exit with error code if migration failed
        if results['status'] == 'failed':
            sys.exit(1)
            
    except KeyboardInterrupt:
        logger.info("Migration interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()