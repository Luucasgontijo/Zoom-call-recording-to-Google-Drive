"""Slack notification client for migration alerts."""

import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from ..config import config

logger = logging.getLogger(__name__)


class SlackNotificationError(Exception):
    """Custom exception for Slack notification errors."""
    pass


class SlackClient:
    """Slack client for sending migration notifications."""
    
    def __init__(self, webhook_url: Optional[str] = None, channel: Optional[str] = None):
        """Initialize Slack client."""
        self.webhook_url = webhook_url or config.slack_webhook_url
        self.channel = channel or config.slack_channel
        
        if not self.webhook_url:
            raise SlackNotificationError("Slack webhook URL not configured")
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    def _send_message(self, payload: Dict[str, Any]) -> bool:
        """Send a message to Slack."""
        try:
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=30,
                headers={'Content-Type': 'application/json'}
            )
            
            response.raise_for_status()
            
            if response.text != "ok":
                logger.warning(f"Slack API returned: {response.text}")
            
            return True
            
        except requests.RequestException as e:
            logger.error(f"Failed to send Slack message: {e}")
            raise SlackNotificationError(f"Failed to send Slack message: {e}")
    
    def send_migration_start_notification(self, run_id: int, expected_recordings: int) -> bool:
        """Send notification when migration starts."""
        try:
            if not config.notifications.notify_on_start:
                return True
            
            payload = {
                "channel": self.channel,
                "username": "Zoom Migration Bot",
                "icon_emoji": ":arrow_right:",
                "attachments": [
                    {
                        "color": "good",
                        "title": "🚀 Zoom Migration Started",
                        "fields": [
                            {
                                "title": "Run ID",
                                "value": f"#{run_id}",
                                "short": True
                            },
                            {
                                "title": "Expected Recordings",
                                "value": str(expected_recordings),
                                "short": True
                            },
                            {
                                "title": "Started At",
                                "value": datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC"),
                                "short": True
                            }
                        ],
                        "footer": "Zoom to Google Drive Migration",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            return self._send_message(payload)
            
        except Exception as e:
            logger.error(f"Failed to send migration start notification: {e}")
            return False
    
    def send_migration_complete_notification(self, run_data: Dict[str, Any]) -> bool:
        """Send notification when migration completes."""
        try:
            if not config.notifications.notify_on_success and run_data.get("recordings_failed", 0) == 0:
                return True
            
            # Determine color based on results
            failed_count = run_data.get("recordings_failed", 0)
            if failed_count == 0:
                color = "good"
                icon = ":white_check_mark:"
                title = "✅ Zoom Migration Completed Successfully"
            elif failed_count < run_data.get("recordings_processed", 1):
                color = "warning"
                icon = ":warning:"
                title = "⚠️ Zoom Migration Completed with Warnings"
            else:
                color = "danger"
                icon = ":x:"
                title = "❌ Zoom Migration Failed"
            
            # Calculate total transfer size
            total_gb = run_data.get("total_bytes_transferred", 0) / (1024**3)
            
            # Calculate duration
            start_time = run_data.get("started_at")
            end_time = run_data.get("completed_at")
            duration_str = "Unknown"
            
            if start_time and end_time:
                if isinstance(start_time, str):
                    start_time = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
                if isinstance(end_time, str):
                    end_time = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
                
                duration = end_time - start_time
                hours, remainder = divmod(duration.total_seconds(), 3600)
                minutes, seconds = divmod(remainder, 60)
                
                if hours > 0:
                    duration_str = f"{int(hours)}h {int(minutes)}m"
                else:
                    duration_str = f"{int(minutes)}m {int(seconds)}s"
            
            payload = {
                "channel": self.channel,
                "username": "Zoom Migration Bot",
                "icon_emoji": icon,
                "attachments": [
                    {
                        "color": color,
                        "title": title,
                        "fields": [
                            {
                                "title": "Run ID",
                                "value": f"#{run_data.get('id', 'Unknown')}",
                                "short": True
                            },
                            {
                                "title": "Duration",
                                "value": duration_str,
                                "short": True
                            },
                            {
                                "title": "Users Processed",
                                "value": str(run_data.get("users_processed", 0)),
                                "short": True
                            },
                            {
                                "title": "Recordings Discovered",
                                "value": str(run_data.get("recordings_discovered", 0)),
                                "short": True
                            },
                            {
                                "title": "Recordings Processed",
                                "value": str(run_data.get("recordings_processed", 0)),
                                "short": True
                            },
                            {
                                "title": "Recordings Succeeded",
                                "value": str(run_data.get("recordings_succeeded", 0)),
                                "short": True
                            },
                            {
                                "title": "Recordings Failed",
                                "value": str(run_data.get("recordings_failed", 0)),
                                "short": True
                            },
                            {
                                "title": "Files Processed",
                                "value": str(run_data.get("files_processed", 0)),
                                "short": True
                            },
                            {
                                "title": "Data Transferred",
                                "value": f"{total_gb:.2f} GB",
                                "short": True
                            }
                        ],
                        "footer": "Zoom to Google Drive Migration",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            return self._send_message(payload)
            
        except Exception as e:
            logger.error(f"Failed to send migration complete notification: {e}")
            return False
    
    def send_error_notification(self, error_type: str, error_message: str, 
                              context: Optional[Dict[str, Any]] = None) -> bool:
        """Send error notification."""
        try:
            if not config.notifications.notify_on_failure:
                return True
            
            fields = [
                {
                    "title": "Error Type",
                    "value": error_type,
                    "short": True
                },
                {
                    "title": "Time",
                    "value": datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC"),
                    "short": True
                }
            ]
            
            # Add context fields if provided
            if context:
                for key, value in context.items():
                    if len(fields) < 8:  # Slack limit
                        fields.append({
                            "title": key.replace("_", " ").title(),
                            "value": str(value),
                            "short": True
                        })
            
            payload = {
                "channel": self.channel,
                "username": "Zoom Migration Bot",
                "icon_emoji": ":rotating_light:",
                "attachments": [
                    {
                        "color": "danger",
                        "title": "🚨 Zoom Migration Error",
                        "text": f"```{error_message}```",
                        "fields": fields,
                        "footer": "Zoom to Google Drive Migration",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            return self._send_message(payload)
            
        except Exception as e:
            logger.error(f"Failed to send error notification: {e}")
            return False
    
    def send_recording_failed_notification(self, recording_uuid: str, topic: str, 
                                         error_message: str, user_email: str) -> bool:
        """Send notification for individual recording failure."""
        try:
            if not config.notifications.notify_on_failure:
                return True
            
            payload = {
                "channel": self.channel,
                "username": "Zoom Migration Bot",
                "icon_emoji": ":warning:",
                "attachments": [
                    {
                        "color": "warning",
                        "title": "⚠️ Recording Migration Failed",
                        "fields": [
                            {
                                "title": "Meeting Topic",
                                "value": topic[:100] + "..." if len(topic) > 100 else topic,
                                "short": False
                            },
                            {
                                "title": "User",
                                "value": user_email,
                                "short": True
                            },
                            {
                                "title": "Meeting UUID",
                                "value": recording_uuid,
                                "short": True
                            },
                            {
                                "title": "Error",
                                "value": error_message[:200] + "..." if len(error_message) > 200 else error_message,
                                "short": False
                            }
                        ],
                        "footer": "Zoom to Google Drive Migration",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            return self._send_message(payload)
            
        except Exception as e:
            logger.error(f"Failed to send recording failed notification: {e}")
            return False
    
    def send_daily_summary(self, summary_data: Dict[str, Any]) -> bool:
        """Send daily migration summary."""
        try:
            if not config.notifications.notify_daily_summary:
                return True
            
            # Calculate success rate
            total_recordings = summary_data.get("total_recordings", 0)
            successful_recordings = summary_data.get("successful_recordings", 0)
            success_rate = (successful_recordings / total_recordings * 100) if total_recordings > 0 else 0
            
            # Determine color based on success rate
            if success_rate >= 95:
                color = "good"
                icon = ":chart_with_upwards_trend:"
            elif success_rate >= 80:
                color = "warning"
                icon = ":chart:"
            else:
                color = "danger"
                icon = ":chart_with_downwards_trend:"
            
            payload = {
                "channel": self.channel,
                "username": "Zoom Migration Bot",
                "icon_emoji": icon,
                "attachments": [
                    {
                        "color": color,
                        "title": "📊 Daily Migration Summary",
                        "fields": [
                            {
                                "title": "Date",
                                "value": datetime.now().strftime("%Y-%m-%d"),
                                "short": True
                            },
                            {
                                "title": "Success Rate",
                                "value": f"{success_rate:.1f}%",
                                "short": True
                            },
                            {
                                "title": "Total Recordings",
                                "value": str(total_recordings),
                                "short": True
                            },
                            {
                                "title": "Successful",
                                "value": str(successful_recordings),
                                "short": True
                            },
                            {
                                "title": "Failed",
                                "value": str(summary_data.get("failed_recordings", 0)),
                                "short": True
                            },
                            {
                                "title": "Data Transferred",
                                "value": f"{summary_data.get('total_gb_transferred', 0):.2f} GB",
                                "short": True
                            }
                        ],
                        "footer": "Zoom to Google Drive Migration",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            return self._send_message(payload)
            
        except Exception as e:
            logger.error(f"Failed to send daily summary: {e}")
            return False
    
    def send_storage_warning(self, storage_info: Dict[str, Any]) -> bool:
        """Send storage space warning."""
        try:
            usage_percentage = storage_info.get("usage_percentage", 0)
            available_gb = storage_info.get("available_gb", 0)
            
            if usage_percentage < 85:  # Only warn if usage is high
                return True
            
            color = "warning" if usage_percentage < 95 else "danger"
            icon = ":warning:" if usage_percentage < 95 else ":rotating_light:"
            
            payload = {
                "channel": self.channel,
                "username": "Zoom Migration Bot",
                "icon_emoji": icon,
                "attachments": [
                    {
                        "color": color,
                        "title": "💾 Google Drive Storage Warning",
                        "text": f"Google Drive storage is {usage_percentage:.1f}% full with {available_gb:.2f} GB remaining.",
                        "fields": [
                            {
                                "title": "Usage",
                                "value": f"{usage_percentage:.1f}%",
                                "short": True
                            },
                            {
                                "title": "Available Space",
                                "value": f"{available_gb:.2f} GB",
                                "short": True
                            },
                            {
                                "title": "Total Used",
                                "value": f"{storage_info.get('usage_gb', 0):.2f} GB",
                                "short": True
                            },
                            {
                                "title": "Total Limit",
                                "value": f"{storage_info.get('limit_gb', 0):.2f} GB",
                                "short": True
                            }
                        ],
                        "footer": "Zoom to Google Drive Migration",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            return self._send_message(payload)
            
        except Exception as e:
            logger.error(f"Failed to send storage warning: {e}")
            return False
    
    def test_notification(self) -> bool:
        """Send a test notification."""
        try:
            payload = {
                "channel": self.channel,
                "username": "Zoom Migration Bot",
                "icon_emoji": ":white_check_mark:",
                "text": "🧪 Test notification from Zoom Migration Bot",
                "attachments": [
                    {
                        "color": "good",
                        "title": "Configuration Test",
                        "text": "If you see this message, Slack notifications are working correctly!",
                        "footer": "Zoom to Google Drive Migration",
                        "ts": int(datetime.now().timestamp())
                    }
                ]
            }
            
            return self._send_message(payload)
            
        except Exception as e:
            logger.error(f"Failed to send test notification: {e}")
            return False