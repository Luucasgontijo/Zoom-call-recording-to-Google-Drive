#!/usr/bin/env python3
"""
Production Daily Migration - Runs automatically every day at midnight EST
"""

import json
import os
import requests
from datetime import datetime, timedelta
from googleapiclient.discovery import build
from google.oauth2 import service_account
import time
from googleapiclient.http import MediaIoBaseUpload
import io
import re
import sys

def log_error(error_type, details, error_message):
    """Log errors to a separate error file for easier debugging"""
    try:
        error_entry = {
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'type': error_type,
            'details': details,
            'error': str(error_message)
        }
        
        error_log_file = 'migration_errors.log'
        with open(error_log_file, 'a', encoding='utf-8') as f:
            f.write(f"{json.dumps(error_entry)}\n")
    except Exception as e:
        print(f"   ⚠️  Failed to write error log: {e}")

def send_slack_notification(message, is_error=False, attach_logs=False, errors_count=0):
    """Send notification to Slack with optional log file attachment"""
    bot_token = os.getenv('SLACK_BOT_TOKEN')
    webhook_url = os.getenv('SLACK_WEBHOOK_URL')
    
    if not bot_token and not webhook_url:
        print("⚠️  No Slack credentials configured")
        return
    
    # Use bot token if available, otherwise webhook
    if bot_token:
        headers = {
            'Authorization': f'Bearer {bot_token}',
            'Content-Type': 'application/json'
        }
        
        emoji = "🚨" if is_error else "🔄"
        color = "#ff0000" if is_error else "#36a64f"
        
        slack_message = {
            'channel': '#tech-slack-app',
            'text': f'{emoji} Zoom Migration Update',
            'attachments': [
                {
                    'color': color,
                    'fields': [
                        {
                            'title': 'Daily Zoom Migration',
                            'value': message,
                            'short': False
                        }
                    ],
                    'footer': 'Daily Migration System',
                    'ts': int(time.time())
                }
            ]
        }
        
        try:
            response = requests.post(
                'https://slack.com/api/chat.postMessage',
                headers=headers,
                json=slack_message
            )
            if response.status_code == 200:
                data = response.json()
                if data.get('ok'):
                    print("✅ Slack notification sent")
                    
                    # Upload log files if requested and there are errors
                    if attach_logs and (os.path.exists('migration_errors.log') or errors_count > 0):
                        upload_log_files_to_slack(bot_token)
                        
                else:
                    print(f"❌ Slack error: {data.get('error')}")
        except Exception as e:
            print(f"❌ Slack notification failed: {e}")
    
    elif webhook_url:
        emoji = "🚨" if is_error else "🔄"
        webhook_message = {
            'text': f'{emoji} {message}'
        }
        
        try:
            response = requests.post(webhook_url, json=webhook_message)
            if response.status_code == 200:
                print("✅ Slack webhook sent")
            else:
                print(f"❌ Slack webhook failed: {response.status_code}")
        except Exception as e:
            print(f"❌ Slack webhook error: {e}")

def upload_log_files_to_slack(bot_token):
    """Upload log files to Slack channel"""
    try:
        files_to_upload = []
        
        # Check for error log
        if os.path.exists('migration_errors.log') and os.path.getsize('migration_errors.log') > 0:
            files_to_upload.append(('migration_errors.log', 'Migration Errors (JSON)'))
        
        # Create a summary of the main log (last 200 lines)
        if os.path.exists('daily_migration.log'):
            try:
                with open('daily_migration.log', 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                    # Get last 200 lines or all lines if fewer
                    last_lines = lines[-200:] if len(lines) > 200 else lines
                    
                # Create summary file
                with open('daily_migration_summary.txt', 'w', encoding='utf-8') as f:
                    f.write(f"Daily Migration Log Summary\n")
                    f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                    f.write(f"Last {len(last_lines)} lines of migration log:\n")
                    f.write("=" * 50 + "\n\n")
                    f.writelines(last_lines)
                
                files_to_upload.append(('daily_migration_summary.txt', 'Migration Log Summary'))
                
            except Exception as e:
                print(f"⚠️  Failed to create log summary: {e}")
        
        # Upload files to Slack
        for filename, title in files_to_upload:
            try:
                with open(filename, 'rb') as f:
                    files = {'file': f}
                    data = {
                        'channels': '#tech-slack-app',
                        'title': title,
                        'filename': filename,
                        'filetype': 'text'
                    }
                    
                    response = requests.post(
                        'https://slack.com/api/files.upload',
                        headers={'Authorization': f'Bearer {bot_token}'},
                        files=files,
                        data=data
                    )
                    
                    if response.status_code == 200:
                        result = response.json()
                        if result.get('ok'):
                            print(f"✅ Uploaded {filename} to Slack")
                        else:
                            print(f"❌ Failed to upload {filename}: {result.get('error')}")
                    else:
                        print(f"❌ HTTP error uploading {filename}: {response.status_code}")
                        
            except Exception as e:
                print(f"❌ Error uploading {filename}: {e}")
                
        # Clean up temporary summary file
        if os.path.exists('daily_migration_summary.txt'):
            os.remove('daily_migration_summary.txt')
            
    except Exception as e:
        print(f"❌ Error in upload_log_files_to_slack: {e}")

def setup_google_drive():
    """Setup Google Drive API with service account and domain delegation"""
    SCOPES = ['https://www.googleapis.com/auth/drive']
    
    # Use service account with domain-wide delegation
    credentials = service_account.Credentials.from_service_account_file(
        'config/service-account-key.json',
        scopes=SCOPES,
        subject='lucas.gontijo@warriorbabe.com'
    )
    
    drive_service = build('drive', 'v3', credentials=credentials)
    return drive_service

def get_zoom_headers():
    """Get Zoom API headers"""
    zoom_account_id = os.getenv('ZOOM_ACCOUNT_ID')
    zoom_client_id = os.getenv('ZOOM_CLIENT_ID')
    zoom_client_secret = os.getenv('ZOOM_CLIENT_SECRET')
    
    # Get access token
    token_url = "https://zoom.us/oauth/token"
    token_data = {
        'grant_type': 'account_credentials',
        'account_id': zoom_account_id
    }
    
    response = requests.post(
        token_url,
        data=token_data,
        auth=(zoom_client_id, zoom_client_secret)
    )
    
    if response.status_code != 200:
        raise Exception(f"Failed to get Zoom token: {response.text}")
    
    access_token = response.json()['access_token']
    
    return {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }

def get_team_folders(drive_service, parent_folder_id):
    """Get existing team member folders"""
    folders = {}
    try:
        page_token = None
        while True:
            query = f"'{parent_folder_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
            results = drive_service.files().list(
                q=query,
                fields="nextPageToken, files(id, name)",
                pageToken=page_token,
                pageSize=100
            ).execute()
            
            items = results.get('files', [])
            for item in items:
                folders[item['name']] = item['id']
            
            page_token = results.get('nextPageToken')
            if not page_token:
                break
                
        return folders
    
    except Exception as e:
        print(f"❌ Error getting team folders: {e}")
        return {}

def get_all_users(headers):
    """Get all users from Zoom"""
    users = []
    page_size = 50
    next_page_token = ""
    
    while True:
        url = f"https://api.zoom.us/v2/users?status=active&page_size={page_size}"
        if next_page_token:
            url += f"&next_page_token={next_page_token}"
        
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            print(f"❌ Error getting users: {response.text}")
            break
        
        data = response.json()
        users.extend(data.get('users', []))
        
        next_page_token = data.get('next_page_token', '')
        if not next_page_token:
            break
    
    return users

def get_user_recordings(headers, user_id, from_date, to_date):
    """Get recordings for a specific user"""
    url = f"https://api.zoom.us/v2/users/{user_id}/recordings"
    params = {
        'from': from_date,
        'to': to_date,
        'page_size': 300
    }
    
    response = requests.get(url, headers=headers, params=params)
    if response.status_code != 200:
        return []
    
    data = response.json()
    return data.get('meetings', [])

def create_folder(drive_service, name, parent_id):
    """Create a folder in Google Drive"""
    # Sanitize folder name - remove problematic characters but keep apostrophes
    sanitized_name = re.sub(r'[<>:"/\\|?*]+', '_', name)
    
    folder_metadata = {
        'name': sanitized_name,
        'parents': [parent_id],
        'mimeType': 'application/vnd.google-apps.folder'
    }
    
    folder = drive_service.files().create(body=folder_metadata, fields='id').execute()
    return folder.get('id')

def folder_exists_simple(drive_service, parent_id, folder_name):
    """Simple folder existence check"""
    try:
        # Sanitize the search name the same way we sanitize folder creation (keep apostrophes)
        sanitized_search_name = re.sub(r'[<>:"/\\|?*]+', '_', folder_name)
        
        # List all folders in parent and check manually
        results = drive_service.files().list(
            q=f"'{parent_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false",
            fields="files(id, name)"
        ).execute()
        
        items = results.get('files', [])
        for item in items:
            if item['name'] == sanitized_search_name:
                return item['id']
        return None
    
    except Exception as e:
        print(f"         ⚠️  Error checking folder: {e}")
        return None

def get_file_extension(file_type, recording_type):
    """Get appropriate file extension based on file type and recording type"""
    if file_type == 'MP4':
        if recording_type == 'active_speaker':
            return 'active_speaker.MP4'
        elif recording_type == 'gallery_view':
            return 'gallery_view.MP4'
        elif recording_type == 'shared_screen_with_speaker_view':
            return 'shared_screen.MP4'
        else:
            return 'video.MP4'
    elif file_type == 'M4A':
        return 'audio_only.M4A'
    elif file_type == 'TIMELINE':
        return 'timeline.TIMELINE'
    elif file_type == 'TRANSCRIPT':
        return 'transcript.VTT'
    elif file_type == 'CHAT':
        return 'chat.TXT'
    elif file_type == 'CC':
        return 'closed_captions.VTT'
    else:
        return f'recording.{file_type.lower()}'

def create_filename(meeting_topic, start_time, file_type, recording_type):
    """Create filename in Zapier format: Topic - StartTime - type.EXT"""
    # Clean the meeting topic - keep apostrophes but remove other problematic characters
    clean_topic = re.sub(r'[<>:"/\\|?*]+', '_', meeting_topic)
    
    # Get the file extension
    extension = get_file_extension(file_type, recording_type)
    
    # Format: "Topic - StartTime - extension"
    filename = f"{clean_topic} - {start_time} - {extension}"
    
    return filename

def upload_file_to_drive(drive_service, file_data, filename, parent_folder_id):
    """Upload file to Google Drive"""
    file_metadata = {
        'name': filename,
        'parents': [parent_folder_id]
    }
    
    media = MediaIoBaseUpload(
        io.BytesIO(file_data),
        mimetype='application/octet-stream',
        resumable=True
    )
    
    file = drive_service.files().create(
        body=file_metadata,
        media_body=media,
        fields='id'
    ).execute()
    
    return file.get('id')

def is_file_processed(recording_file):
    """Check if a recording file is fully processed"""
    status = recording_file.get('status', '').lower()
    file_size = recording_file.get('file_size', 0)
    
    return status == 'completed' and file_size > 0

def delete_zoom_recording(headers, meeting_uuid, recording_file_id):
    """Move a recording file to Zoom's trash after successful upload"""
    try:
        # URL to move recording file to trash (not permanent delete)
        url = f"https://api.zoom.us/v2/meetings/{meeting_uuid}/recordings/{recording_file_id}"
        
        # Use DELETE with action=trash to move to trash instead of permanent deletion
        params = {'action': 'trash'}
        response = requests.delete(url, headers=headers, params=params)
        
        if response.status_code == 204:
            return True, "success"
        else:
            # Parse specific error reasons
            error_text = response.text
            if "3332" in error_text or "Zoom IQ" in error_text:
                reason = "Protected by Zoom IQ for Sales"
                print(f"         🔒 {reason}")
            elif "3301" in error_text:
                reason = "Recording not found or already deleted"
                print(f"         ⚠️  {reason}")
            elif "3300" in error_text:
                reason = "Cannot delete recording (may be processing)"
                print(f"         ⚠️  {reason}")
            else:
                reason = f"HTTP {response.status_code}: {error_text}"
                print(f"         ❌ Failed to delete: {reason}")
            
            return False, reason
            
    except Exception as e:
        reason = f"Network/API error: {str(e)}"
        print(f"         ⚠️  Error moving to trash: {reason}")
        return False, reason

def is_recording_older_than_days(recording_start_time, days=19):
    """Check if a recording is older than specified number of days"""
    try:
        recording_date = datetime.fromisoformat(recording_start_time.replace('Z', '+00:00'))
        cutoff_date = datetime.now().replace(tzinfo=recording_date.tzinfo) - timedelta(days=days)
        return recording_date < cutoff_date
    except Exception as e:
        print(f"⚠️  Error checking recording age: {e}")
        return False

def cleanup_old_zoom_recordings(headers, days_threshold=19):
    """Clean up Zoom recordings older than specified days"""
    print(f"\n🧹 CLEANUP: Deleting recordings older than {days_threshold} days...")
    cleanup_stats = {
        'total_checked': 0,
        'old_recordings': 0,
        'deleted_from_zoom': 0,
        'failed_deletions': 0,
        'protected_by_zoom_iq': 0,
        'gb_freed': 0.0,
        'failure_reasons': {}
    }
    
    try:
        # Get all users
        users = get_all_users(headers)
        print(f"   📋 Checking {len(users)} users for old recordings...")
        
        for i, user in enumerate(users, 1):
            user_id = user['id']
            user_email = user['email']
            
            # Progress log every 20 users
            if i % 20 == 0:
                print(f"   📊 Cleanup progress: {i}/{len(users)} users processed...")
                
            # Get recordings for the last 30 days to catch old recordings
            from_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
            to_date = datetime.now().strftime('%Y-%m-%d')
            
            try:
                meetings = get_user_recordings(headers, user_id, from_date, to_date)
                
                for meeting in meetings:
                    meeting_uuid = meeting.get('uuid', '')
                    start_time = meeting.get('start_time', '')
                    topic = meeting.get('topic', 'Unknown Topic')
                    
                    # Check if recording is older than threshold
                    if not is_recording_older_than_days(start_time, days_threshold):
                        continue
                        
                    cleanup_stats['old_recordings'] += 1
                    
                    # Process each recording file
                    recording_files = meeting.get('recording_files', [])
                    for file_info in recording_files:
                        cleanup_stats['total_checked'] += 1
                        
                        if file_info.get('status') != 'completed':
                            continue
                            
                        file_size = file_info.get('file_size', 0)
                        file_type = file_info.get('file_type', 'unknown')
                        
                        print(f"   🗑️  Deleting old file: {topic[:50]}... - {file_type}")
                        print(f"       📅 Recording date: {start_time[:10]}")
                        print(f"       👤 User: {user_email}")
                        
                        # Delete from Zoom
                        recording_file_id = file_info.get('id')
                        success, reason = delete_zoom_recording(headers, meeting_uuid, recording_file_id)
                        
                        if success:
                            cleanup_stats['deleted_from_zoom'] += 1
                            cleanup_stats['gb_freed'] += file_size / (1024**3)  # Convert to GB
                            print(f"       ✅ Successfully deleted from Zoom")
                        else:
                            # Check if it's protected by Zoom IQ (expected behavior, not a failure)
                            if "Protected by Zoom IQ for Sales" in reason:
                                cleanup_stats['protected_by_zoom_iq'] += 1
                            else:
                                # Only count as failure if it's NOT protected by Zoom IQ
                                cleanup_stats['failed_deletions'] += 1
                            # Track failure reasons for reporting
                            if reason not in cleanup_stats['failure_reasons']:
                                cleanup_stats['failure_reasons'][reason] = 0
                            cleanup_stats['failure_reasons'][reason] += 1
                                
            except Exception as e:
                print(f"   ⚠️  Error processing user {user_email}: {e}")
                continue
                
    except Exception as e:
        print(f"   ❌ Cleanup process failed: {e}")
        log_error('cleanup_failed', {'error': str(e)}, e)
        
    return cleanup_stats

def main():
    # Configuration flags
    DELETE_FILES_AFTER_UPLOAD = False  # Set to True to enable trash functionality
    
    print("🌙 DAILY PRODUCTION MIGRATION")
    print("=" * 40)
    print(f"📅 Date: {datetime.now().strftime('%Y-%m-%d')}")
    print(f"🕐 Time: {datetime.now().strftime('%H:%M:%S EST')}")
    print("🔄 Checking for yesterday's recordings...")
    if DELETE_FILES_AFTER_UPLOAD:
        print("🗑️  TRASH MODE: Files will be moved to Zoom trash after upload")
    else:
        print("💾 SAFE MODE: Files will remain in Zoom (trash disabled)")
    print()
    
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv('.env')
    
    # Send start notification
    start_time = datetime.now()
    send_slack_notification(f"🌙 *Daily Migration Started*\nDate: {start_time.strftime('%Y-%m-%d')}\nChecking yesterday's Zoom recordings...")
    
    try:
        print("🔐 Authenticating with Zoom...")
        headers = get_zoom_headers()
        
        print("🔐 Setting up Google Drive...")
        drive_service = setup_google_drive()
        
        # Target folder ID
        target_folder_id = "1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb"
        
        print("🔍 Testing Google Drive access...")
        try:
            folder_info = drive_service.files().get(fileId=target_folder_id).execute()
            print(f"✅ Successfully connected to: {folder_info.get('name')}")
        except Exception as e:
            error_msg = f"❌ Cannot access target folder: {e}"
            print(error_msg)
            send_slack_notification(f"🚨 *Daily Migration Failed*\n\nError: Cannot access Google Drive target folder\nDetails: {str(e)}", is_error=True)
            return 1
        
        print("🔍 Quick scan of team member folders...")
        team_folders = get_team_folders(drive_service, target_folder_id)
        print(f"✅ Found {len(team_folders)} team folders")
        
        print("👥 Getting all users...")
        users = get_all_users(headers)
        print(f"📊 Found {len(users)} total users")
        
        # Check recordings from yesterday only (for daily runs)
        yesterday = datetime.now() - timedelta(days=1)
        from_date = yesterday.strftime('%Y-%m-%d')
        to_date = yesterday.strftime('%Y-%m-%d')
        
        print(f"📅 Processing recordings from {from_date}")
        print()
        
        files_uploaded = 0
        meetings_skipped = 0
        users_with_recordings = 0
        processing_errors = 0
        files_deleted = 0
        gb_deleted = 0.0
        skip_reasons = {
            'already_exists': 0,
            'still_processing': 0,
            'no_files': 0,
            'folder_creation_failed': 0,
            'other': 0
        }
        
        # Check ALL users (not just 20) for production
        for i, user in enumerate(users, 1):
            user_email = user.get('email', '')
            user_display_name = user.get('display_name', user_email)
            
            if i % 20 == 0:  # Progress update every 20 users
                print(f"📧 Progress: {i}/{len(users)} users checked...")
            
            # Get recordings for this user
            meetings = get_user_recordings(headers, user['id'], from_date, to_date)
            
            if not meetings:
                continue
            
            users_with_recordings += 1
            print(f"📧 User {i}/{len(users)}: {user_display_name} ({len(meetings)} meetings)")
            
            # Find or create team member folder
            team_folder_id = team_folders.get(user_display_name)
            if not team_folder_id:
                try:
                    print(f"   📁 Creating new folder: {user_display_name}")
                    team_folder_id = create_folder(drive_service, user_display_name, target_folder_id)
                    team_folders[user_display_name] = team_folder_id
                except Exception as e:
                    error_details = f"USER: {user_display_name} | FOLDER_TYPE: Team | ERROR: {str(e)}"
                    print(f"   ❌ Failed to create team folder: {e}")
                    print(f"   📋 Error details: {error_details}")
                    log_error('team_folder_creation', {
                        'user': user_display_name,
                        'folder_type': 'team',
                        'target_folder_id': target_folder_id
                    }, e)
                    processing_errors += 1
                    continue
            
            # Process each meeting
            for meeting in meetings:
                meeting_topic = meeting.get('topic', 'Unknown Meeting')
                meeting_start = meeting.get('start_time', '')
                
                # Create folder name with timestamp at the end
                folder_name = f"{meeting_topic} - {meeting_start}"
                
                # Check if meeting folder already exists
                meeting_folder_id = folder_exists_simple(drive_service, team_folder_id, folder_name)
                
                if meeting_folder_id:
                    print(f"      ⏭️  SKIP: {folder_name} (already exists)")
                    meetings_skipped += 1
                    skip_reasons['already_exists'] += 1
                    continue
                
                # Check if files are processed
                recording_files = meeting.get('recording_files', [])
                if not recording_files:
                    print(f"      ⏭️  SKIP: {meeting_topic} (no recording files)")
                    meetings_skipped += 1
                    skip_reasons['no_files'] += 1
                    continue
                    
                processed_files = [f for f in recording_files if is_file_processed(f)]
                
                if not processed_files:
                    print(f"      ⏳ SKIP: {meeting_topic} (files still processing)")
                    meetings_skipped += 1
                    skip_reasons['still_processing'] += 1
                    continue
                
                print(f"      ✅ NEW: {folder_name} ({len(processed_files)} files)")
                
                try:
                    # Create meeting folder with timestamp
                    meeting_folder_id = create_folder(drive_service, folder_name, team_folder_id)
                    
                    # Upload each processed file
                    for recording_file in processed_files:
                        file_type = recording_file.get('file_type', 'unknown')
                        recording_type = recording_file.get('recording_type', '')
                        download_url = recording_file.get('download_url', '')
                        file_size_mb = recording_file.get('file_size', 0) / (1024 * 1024)
                        
                        # Create proper filename
                        filename = create_filename(meeting_topic, meeting_start, file_type, recording_type)
                        
                        if not download_url:
                            print(f"         ❌ No download URL for {filename}")
                            continue
                        
                        print(f"         📥 {filename} ({file_size_mb:.1f} MB)")
                        
                        try:
                            # Download file
                            response = requests.get(download_url, headers=headers, timeout=300)
                            response.raise_for_status()
                            
                            # Upload to Google Drive
                            upload_file_to_drive(drive_service, response.content, filename, meeting_folder_id)
                            print(f"         ✅ Uploaded to Drive")
                            
                            # Conditionally delete from Zoom after successful upload
                            if DELETE_FILES_AFTER_UPLOAD:
                                print(f"         🗑️  Moving to Zoom trash...")
                                if delete_zoom_recording(headers, meeting.get('uuid'), recording_file.get('id')):
                                    print(f"         ✅ Moved to Zoom trash")
                                    files_deleted += 1
                                    # Track GB deleted
                                    file_size_gb = file_size_mb / 1024
                                    gb_deleted += file_size_gb
                                else:
                                    print(f"         ⚠️  Failed to move to Zoom trash (file uploaded successfully)")
                            else:
                                print(f"         💾 Kept in Zoom (trash disabled)")
                            
                            files_uploaded += 1
                            
                        except Exception as e:
                            error_details = f"USER: {user_display_name} | MEETING: {meeting_topic} | FILE: {filename} | ERROR: {str(e)}"
                            print(f"         ❌ Upload failed: {e}")
                            print(f"         📋 Error details: {error_details}")
                            log_error('file_upload', {
                                'user': user_display_name,
                                'meeting': meeting_topic,
                                'filename': filename,
                                'file_size_mb': file_size_mb,
                                'download_url': download_url[:100] + '...' if len(download_url) > 100 else download_url
                            }, e)
                            processing_errors += 1
                            continue
                    
                except Exception as e:
                    error_details = f"USER: {user_display_name} | MEETING: {meeting_topic} | ERROR: {str(e)}"
                    print(f"      ❌ Failed to process meeting: {e}")
                    print(f"      📋 Error details: {error_details}")
                    log_error('meeting_processing', {
                        'user': user_display_name,
                        'meeting': meeting_topic,
                        'folder_name': folder_name
                    }, e)
                    processing_errors += 1
                    skip_reasons['folder_creation_failed'] += 1
                    continue
        
        # Run cleanup for old recordings (19+ days)
        cleanup_stats = cleanup_old_zoom_recordings(headers, days_threshold=19)
        
        end_time = datetime.now()
        duration = end_time - start_time
        
        print("\n" + "=" * 40)
        print("🎉 DAILY MIGRATION COMPLETED!")
        print(f"   📊 Total users: {len(users)}")
        print(f"   👥 Users with recordings: {users_with_recordings}")
        print(f"   📤 Files uploaded: {files_uploaded}")
        if DELETE_FILES_AFTER_UPLOAD:
            print(f"   🗑️  Files moved to Zoom trash: {files_deleted}")
            print(f"   💾 GB moved to trash: {gb_deleted:.2f} GB")
        else:
            print(f"   💾 Files kept in Zoom: {files_uploaded}")
        print(f"   ⏭️  Meetings skipped: {meetings_skipped}")
        print(f"      • Already exists: {skip_reasons['already_exists']}")
        print(f"      • Still processing: {skip_reasons['still_processing']}")
        print(f"      • No files: {skip_reasons['no_files']}")
        print(f"      • Folder creation failed: {skip_reasons['folder_creation_failed']}")
        print(f"   ❌ Processing errors: {processing_errors}")
        print(f"   🧹 CLEANUP STATS:")
        print(f"      • Old recordings deleted: {cleanup_stats['deleted_from_zoom']}")
        print(f"      • GB freed from Zoom: {cleanup_stats['gb_freed']:.2f} GB")
        print(f"      • Protected by Zoom IQ: {cleanup_stats['protected_by_zoom_iq']}")
        print(f"      • Failed deletions: {cleanup_stats['failed_deletions']}")
        if cleanup_stats.get('failure_reasons'):
            print(f"      • Failure breakdown:")
            for reason, count in cleanup_stats['failure_reasons'].items():
                print(f"        - {reason}: {count} files")
        print(f"   ⏱️  Duration: {duration.seconds//60}m {duration.seconds%60}s")
        print(f"   🔗 View: https://drive.google.com/drive/folders/1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb")
        
        # Send completion notification
        if files_uploaded > 0:
            skip_details = f"• Already exists: {skip_reasons['already_exists']}\n• Still processing: {skip_reasons['still_processing']}\n• No files: {skip_reasons['no_files']}\n• Folder creation failed: {skip_reasons['folder_creation_failed']}"
            
            # Build cleanup details with failure reasons
            cleanup_details = f"• Old recordings deleted: {cleanup_stats['deleted_from_zoom']}\n• GB freed: {cleanup_stats['gb_freed']:.2f} GB\n• Protected by Zoom IQ: {cleanup_stats['protected_by_zoom_iq']}\n• Failed deletions: {cleanup_stats['failed_deletions']}"
            if cleanup_stats.get('failure_reasons'):
                cleanup_details += "\n• Failure reasons:"
                for reason, count in cleanup_stats['failure_reasons'].items():
                    cleanup_details += f"\n  - {reason}: {count}"
            
            if DELETE_FILES_AFTER_UPLOAD:
                send_slack_notification(f"✅ *Daily Migration Completed!*\n\n📊 *Results for {from_date}:*\n• Files uploaded: {files_uploaded}\n• Files moved to Zoom trash: {files_deleted}\n• GB moved to trash: {gb_deleted:.2f} GB\n• Users with recordings: {users_with_recordings}\n• Meetings skipped: {meetings_skipped}\n{skip_details}\n• Processing errors: {processing_errors}\n\n🧹 *Cleanup (19+ days):*\n{cleanup_details}\n\n• Duration: {duration.seconds//60}m {duration.seconds%60}s\n\n🔗 [View Files](https://drive.google.com/drive/folders/1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb)", attach_logs=(processing_errors > 0), errors_count=processing_errors)
            else:
                send_slack_notification(f"✅ *Daily Migration Completed!*\n\n📊 *Results for {from_date}:*\n• Files uploaded: {files_uploaded}\n• Files kept in Zoom: {files_uploaded}\n• Users with recordings: {users_with_recordings}\n• Meetings skipped: {meetings_skipped}\n{skip_details}\n• Processing errors: {processing_errors}\n\n🧹 *Cleanup (19+ days):*\n{cleanup_details}\n\n• Duration: {duration.seconds//60}m {duration.seconds%60}s\n\n💾 *Safe mode: Files remain in Zoom*\n🔗 [View Files](https://drive.google.com/drive/folders/1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb)", attach_logs=(processing_errors > 0), errors_count=processing_errors)
        else:
            skip_details = f"• Already exists: {skip_reasons['already_exists']}\n• Still processing: {skip_reasons['still_processing']}\n• No files: {skip_reasons['no_files']}\n• Folder creation failed: {skip_reasons['folder_creation_failed']}"
            
            # Build cleanup details with failure reasons
            cleanup_details = f"• Old recordings deleted: {cleanup_stats['deleted_from_zoom']}\n• GB freed: {cleanup_stats['gb_freed']:.2f} GB\n• Protected by Zoom IQ: {cleanup_stats['protected_by_zoom_iq']}\n• Failed deletions: {cleanup_stats['failed_deletions']}"
            if cleanup_stats.get('failure_reasons'):
                cleanup_details += "\n• Failure reasons:"
                for reason, count in cleanup_stats['failure_reasons'].items():
                    cleanup_details += f"\n  - {reason}: {count}"
                    
            send_slack_notification(f"ℹ️ *Daily Migration - No New Files*\n\n📊 *Results for {from_date}:*\n• No new recordings found\n• Users checked: {len(users)}\n• Meetings skipped: {meetings_skipped}\n{skip_details}\n\n🧹 *Cleanup (19+ days):*\n{cleanup_details}\n\n• Duration: {duration.seconds//60}m {duration.seconds%60}s", attach_logs=(processing_errors > 0), errors_count=processing_errors)
        
        return 0
        
    except Exception as e:
        error_msg = f"🚨 Daily migration failed with error: {str(e)}"
        print(error_msg)
        send_slack_notification(f"🚨 *Daily Migration Failed*\n\nError: {str(e)}", is_error=True, attach_logs=True, errors_count=1)
        return 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
