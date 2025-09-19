"""Notifications package initialization."""

from .slack_client import SlackClient, SlackNotificationError
from .manager import NotificationManager, notification_manager

__all__ = [
    'SlackClient',
    'SlackNotificationError',
    'NotificationManager',
    'notification_manager'
]