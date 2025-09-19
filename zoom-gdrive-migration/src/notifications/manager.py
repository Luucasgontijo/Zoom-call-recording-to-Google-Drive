"""Notification manager for coordinating all notification channels."""

import logging
from typing import Dict, List, Optional, Any

from .slack_client import SlackClient, SlackNotificationError
from ..config import config

logger = logging.getLogger(__name__)


class NotificationManager:
    """Manages all notification channels and routing."""
    
    def __init__(self, slack_client: Optional[SlackClient] = None):
        """Initialize notification manager."""
        self.slack_client = None
        
        # Initialize Slack client if enabled
        if config.notifications.slack_enabled:
            try:
                self.slack_client = slack_client or SlackClient()
                logger.info("Slack notifications enabled")
            except SlackNotificationError as e:
                logger.warning(f"Failed to initialize Slack client: {e}")
                self.slack_client = None
        
        # TODO: Add email client initialization when implemented
        self.email_enabled = False
    
    def send_migration_start(self, run_id: int, expected_recordings: int) -> bool:
        """Send migration start notification to all enabled channels."""
        success = True
        
        if self.slack_client and config.notifications.notify_on_start:
            try:
                slack_success = self.slack_client.send_migration_start_notification(run_id, expected_recordings)
                if not slack_success:
                    logger.warning("Failed to send Slack migration start notification")
                    success = False
            except Exception as e:
                logger.error(f"Error sending Slack migration start notification: {e}")
                success = False
        
        return success
    
    def send_migration_complete(self, run_data: Dict[str, Any]) -> bool:
        """Send migration completion notification to all enabled channels."""
        success = True
        
        if self.slack_client:
            try:
                slack_success = self.slack_client.send_migration_complete_notification(run_data)
                if not slack_success:
                    logger.warning("Failed to send Slack migration complete notification")
                    success = False
            except Exception as e:
                logger.error(f"Error sending Slack migration complete notification: {e}")
                success = False
        
        return success
    
    def send_error_alert(self, error_type: str, error_message: str, 
                        context: Optional[Dict[str, Any]] = None) -> bool:
        """Send error alert to all enabled channels."""
        success = True
        
        if self.slack_client and config.notifications.notify_on_failure:
            try:
                slack_success = self.slack_client.send_error_notification(error_type, error_message, context)
                if not slack_success:
                    logger.warning("Failed to send Slack error notification")
                    success = False
            except Exception as e:
                logger.error(f"Error sending Slack error notification: {e}")
                success = False
        
        return success
    
    def send_recording_failure(self, recording_uuid: str, topic: str, 
                             error_message: str, user_email: str) -> bool:
        """Send recording failure notification to all enabled channels."""
        success = True
        
        if self.slack_client and config.notifications.notify_on_failure:
            try:
                slack_success = self.slack_client.send_recording_failed_notification(
                    recording_uuid, topic, error_message, user_email
                )
                if not slack_success:
                    logger.warning("Failed to send Slack recording failure notification")
                    success = False
            except Exception as e:
                logger.error(f"Error sending Slack recording failure notification: {e}")
                success = False
        
        return success
    
    def send_daily_summary(self, summary_data: Dict[str, Any]) -> bool:
        """Send daily summary to all enabled channels."""
        success = True
        
        if self.slack_client and config.notifications.notify_daily_summary:
            try:
                slack_success = self.slack_client.send_daily_summary(summary_data)
                if not slack_success:
                    logger.warning("Failed to send Slack daily summary")
                    success = False
            except Exception as e:
                logger.error(f"Error sending Slack daily summary: {e}")
                success = False
        
        return success
    
    def send_storage_warning(self, storage_info: Dict[str, Any]) -> bool:
        """Send storage warning to all enabled channels."""
        success = True
        
        if self.slack_client:
            try:
                slack_success = self.slack_client.send_storage_warning(storage_info)
                if not slack_success:
                    logger.warning("Failed to send Slack storage warning")
                    success = False
            except Exception as e:
                logger.error(f"Error sending Slack storage warning: {e}")
                success = False
        
        return success
    
    def test_notifications(self) -> Dict[str, bool]:
        """Test all notification channels."""
        results = {}
        
        # Test Slack
        if self.slack_client:
            try:
                results['slack'] = self.slack_client.test_notification()
                if results['slack']:
                    logger.info("Slack notification test successful")
                else:
                    logger.error("Slack notification test failed")
            except Exception as e:
                logger.error(f"Slack notification test error: {e}")
                results['slack'] = False
        else:
            results['slack'] = False
            logger.info("Slack notifications not configured")
        
        # TODO: Add email testing when implemented
        results['email'] = False
        
        return results
    
    def get_notification_status(self) -> Dict[str, Any]:
        """Get status of all notification channels."""
        return {
            'slack': {
                'enabled': config.notifications.slack_enabled,
                'configured': self.slack_client is not None,
                'notify_on_start': config.notifications.notify_on_start,
                'notify_on_success': config.notifications.notify_on_success,
                'notify_on_failure': config.notifications.notify_on_failure,
                'notify_daily_summary': config.notifications.notify_daily_summary
            },
            'email': {
                'enabled': config.notifications.email_enabled,
                'configured': self.email_enabled
            }
        }


# Global notification manager instance
notification_manager = NotificationManager()