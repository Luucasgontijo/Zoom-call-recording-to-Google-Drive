#!/usr/bin/env python3
"""
Production Daily Migration with Cleanup - Optimized with Progress Logs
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
        payload = {
            'channel': '#tech-slack-app',
            'text': f"{emoji} {message}",
            'username': 'Zoom Migration Bot'
        }
        
        # Send message
        try:
            response = requests.post('https://slack.com/api/chat.postMessage', 
                                   json=payload, headers=headers)
            
            # Upload log files if requested and errors exist
            if attach_logs and errors_count > 0:
                upload_log_files_to_slack(bot_token, errors_count)
                
        except Exception as e:
            print(f"⚠️  Failed to send Slack notification: {e}")
    else:
        # Fallback to webhook
        try:
            payload = {'text': f"🔄 {message}"}
            requests.post(webhook_url, json=payload)
        except Exception as e:
            print(f"⚠️  Failed to send Slack webhook: {e}")

def upload_log_files_to_slack(bot_token, errors_count):
    """Upload log files to Slack channel"""
    try:
        log_files = ['migration_errors.log']
        
        for log_file in log_files:
            if os.path.exists(log_file):
                with open(log_file, 'rb') as f:
                    files = {'file': f}
                    data = {
                        'channels': '#tech-slack-app',
                        'filename': log_file,
                        'title': f'Migration Error Log ({errors_count} errors)',
                        'initial_comment': f'📄 Log file with {errors_count} error(s) from migration'
                    }
                    headers = {'Authorization': f'Bearer {bot_token}'}
                    
                    response = requests.post('https://slack.com/api/files.upload',
                                           headers=headers, data=data, files=files)
                    
                    if response.status_code == 200:
                        print(f"   📎 Uploaded {log_file} to Slack")
                    else:
                        print(f"   ⚠️  Failed to upload {log_file}: {response.text}")
                        
    except Exception as e:
        print(f"   ⚠️  Error uploading log files: {e}")

def get_zoom_headers():
    """Generate headers for Zoom API requests using Server-to-Server OAuth"""
    account_id = os.getenv('ZOOM_ACCOUNT_ID')
    client_id = os.getenv('ZOOM_CLIENT_ID')
    client_secret = os.getenv('ZOOM_CLIENT_SECRET')
    
    if not all([account_id, client_id, client_secret]):
        raise ValueError("Missing Zoom credentials in environment variables")
    
    # Get access token
    token_url = "https://zoom.us/oauth/token"
    token_data = {
        'grant_type': 'account_credentials',
        'account_id': account_id
    }
    
    response = requests.post(token_url, 
                           data=token_data,
                           auth=(client_id, client_secret))
    
    if response.status_code != 200:
        raise Exception(f"Failed to get Zoom access token: {response.text}")
    
    access_token = response.json()['access_token']
    
    return {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }

def setup_google_drive():
    """Set up Google Drive service with service account"""
    service_account_files = [
        'config/service-account-key.json',
        'service-account-key.json',
        'google-credentials.json'
    ]
    
    service_account_file = None
    for file_path in service_account_files:
        if os.path.exists(file_path):
            service_account_file = file_path
            break
    
    if not service_account_file:
        raise FileNotFoundError(f"Service account file not found. Tried: {', '.join(service_account_files)}")
    
    # Define the required scopes
    scopes = ['https://www.googleapis.com/auth/drive']
    
    # Load credentials and delegate domain-wide authority
    credentials = service_account.Credentials.from_service_account_file(
        service_account_file, scopes=scopes)
    
    # Delegate to the specific user
    delegated_credentials = credentials.with_subject('lucas.gontijo@warriorbabe.com')
    
    # Build the service
    service = build('drive', 'v3', credentials=delegated_credentials)
    
    return service

def get_all_users(headers):
    """Get all active users from Zoom"""
    all_users = []
    next_page_token = None
    
    while True:
        url = "https://api.zoom.us/v2/users"
        params = {
            'status': 'active',
            'page_size': 300
        }
        
        if next_page_token:
            params['next_page_token'] = next_page_token
        
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code != 200:
            print(f"Failed to get users: {response.status_code} - {response.text}")
            break
        
        data = response.json()
        users = data.get('users', [])
        all_users.extend(users)
        
        next_page_token = data.get('next_page_token')
        if not next_page_token:
            break
    
    return all_users

def get_user_recordings(headers, user_id, from_date, to_date):
    """Get recordings for a specific user within date range"""
    recordings_url = f"https://api.zoom.us/v2/users/{user_id}/recordings"
    recordings_params = {
        'from': from_date,
        'to': to_date,
        'page_size': 300
    }
    
    try:
        recordings_response = requests.get(recordings_url, headers=headers, params=recordings_params)
        
        if recordings_response.status_code == 200:
            recordings_data = recordings_response.json()
            return recordings_data.get('meetings', [])
        else:
            return []
    except Exception as e:
        print(f"Error getting recordings for user {user_id}: {e}")
        return []

def get_team_folders(drive_service, parent_folder_id):
    """Get all team member folders from Google Drive"""
    try:
        query = f"'{parent_folder_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
        results = drive_service.files().list(q=query, fields="files(id, name)").execute()
        folders = results.get('files', [])
        
        folder_dict = {}
        for folder in folders:
            folder_dict[folder['name']] = folder['id']
        
        return folder_dict
    except Exception as e:
        print(f"Error getting team folders: {e}")
        return {}

def create_folder(drive_service, folder_name, parent_folder_id):
    """Create a new folder in Google Drive"""
    try:
        folder_metadata = {
            'name': folder_name,
            'mimeType': 'application/vnd.google-apps.folder',
            'parents': [parent_folder_id]
        }
        
        folder = drive_service.files().create(body=folder_metadata).execute()
        return folder.get('id')
    except Exception as e:
        print(f"Error creating folder {folder_name}: {e}")
        return None

def folder_exists_simple(drive_service, parent_folder_id, folder_name):
    """Check if a folder exists and return its ID"""
    try:
        # Escape special characters in folder name for Google Drive query
        escaped_folder_name = folder_name.replace("'", "\\'").replace("\\", "\\\\")
        
        # Debug: print what we're searching for
        print(f"      🔍 Searching for folder: '{folder_name}'")
        
        query = f"'{parent_folder_id}' in parents and name='{escaped_folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        results = drive_service.files().list(q=query, fields="files(id, name)").execute()
        folders = results.get('files', [])
        
        if folders:
            print(f"      ✅ Found existing folder: '{folders[0].get('name', 'Unknown')}'")
            return folders[0]['id']
            
        print(f"      ❌ Folder not found, will create new one")
        return None
    except Exception as e:
        print(f"      ⚠️  Error checking if folder exists: {e}")
        return None

def is_file_processed(file_info):
    """Check if a recording file is fully processed and ready for download"""
    status = file_info.get('status', '')
    download_url = file_info.get('download_url', '')
    file_size = file_info.get('file_size', 0)
    
    return status == 'completed' and download_url and file_size > 0

def create_filename(topic, start_time, file_type, recording_type):
    """Create a standardized filename"""
    # Clean the topic
    clean_topic = re.sub(r'[^\w\s-]', '', topic).strip()
    clean_topic = re.sub(r'\s+', ' ', clean_topic)
    
    # Format the timestamp
    try:
        meeting_start = datetime.fromisoformat(start_time.replace('Z', '+00:00'))
        timestamp = meeting_start.strftime('%Y-%m-%d %H:%M')
    except:
        timestamp = start_time[:16].replace('T', ' ')
    
    # Determine file extension
    extension_map = {
        'MP4': 'mp4',
        'M4A': 'm4a',
        'CHAT': 'txt',
        'TRANSCRIPT': 'vtt',
        'CSV': 'csv'
    }
    
    extension = extension_map.get(file_type, 'unknown')
    
    return f"{clean_topic} - {timestamp} - {file_type.lower()}.{extension}"

def upload_file_to_drive(drive_service, file_url, filename, folder_id, headers):
    """Download file from Zoom and upload to Google Drive"""
    try:
        # Download file from Zoom
        download_response = requests.get(file_url, headers=headers, stream=True)
        
        if download_response.status_code != 200:
            raise Exception(f"Failed to download file: {download_response.status_code}")
        
        # Upload to Google Drive
        file_metadata = {
            'name': filename,
            'parents': [folder_id]
        }
        
        # Create media upload from stream
        media_body = MediaIoBaseUpload(
            io.BytesIO(download_response.content),
            mimetype='application/octet-stream'
        )
        
        file = drive_service.files().create(
            body=file_metadata,
            media_body=media_body
        ).execute()
        
        return file.get('id')
        
    except Exception as e:
        raise Exception(f"Upload failed: {str(e)}")

def delete_zoom_recording(headers, meeting_uuid, recording_file_id):
    """Move a recording file to Zoom's trash after successful upload"""
    try:
        url = f"https://api.zoom.us/v2/meetings/{meeting_uuid}/recordings/{recording_file_id}"
        params = {'action': 'trash'}
        response = requests.delete(url, headers=headers, params=params)
        
        if response.status_code == 204:
            return True
        else:
            print(f"         ⚠️  Failed to move to trash: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        print(f"         ⚠️  Error moving to trash: {e}")
        return False

def is_recording_older_than_days(recording_start_time, days=19):
    """Check if a recording is older than specified number of days"""
    try:
        recording_date = datetime.fromisoformat(recording_start_time.replace('Z', '+00:00'))
        cutoff_date = datetime.now().replace(tzinfo=recording_date.tzinfo) - timedelta(days=days)
        return recording_date < cutoff_date
    except Exception as e:
        print(f"         ⚠️  Error checking recording age: {e}")
        return False

def file_exists_in_drive(drive_service, filename, folder_id):
    """Check if a file with the specific name exists in the Google Drive folder or its subfolders"""
    try:
        # Escape single quotes in filename for query
        escaped_filename = filename.replace("'", "\\'")
        query = f"name='{escaped_filename}' and '{folder_id}' in parents and trashed=false"
        results = drive_service.files().list(q=query, fields="files(id, name)").execute()
        files = results.get('files', [])
        
        if files:
            return True
            
        # Also search in subfolders recursively (limit depth to avoid timeout)
        subfolder_query = f"'{folder_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
        subfolder_results = drive_service.files().list(q=subfolder_query, fields="files(id, name)").execute()
        subfolders = subfolder_results.get('files', [])
        
        # Limit subfolder search to first 50 folders to avoid timeout
        for subfolder in subfolders[:50]:
            if file_exists_in_drive(drive_service, filename, subfolder['id']):
                return True
                
        return False
        
    except Exception as e:
        print(f"         ⚠️  Error checking file existence in Drive: {e}")
        return False

def cleanup_old_zoom_recordings(headers, drive_service, target_folder_id, days_threshold=19):
    """Clean up Zoom recordings older than specified days that already exist in Google Drive"""
    print(f"\n🧹 CLEANUP: Checking for recordings older than {days_threshold} days...")
    cleanup_stats = {
        'total_checked': 0,
        'old_recordings': 0,
        'already_in_drive': 0,
        'deleted_from_zoom': 0,
        'failed_deletions': 0,
        'gb_freed': 0.0
    }
    
    try:
        user_url = "https://api.zoom.us/v2/users"
        user_params = {'status': 'active', 'page_size': 300}
        user_response = requests.get(user_url, headers=headers, params=user_params)
        
        if user_response.status_code != 200:
            print(f"   ❌ Failed to get users: {user_response.status_code}")
            return cleanup_stats
            
        users = user_response.json().get('users', [])
        print(f"   📋 Checking {min(len(users), 50)} users for old recordings... (limited for speed)")
        
        # Limit to first 50 users for faster processing
        for i, user in enumerate(users[:50], 1):
            user_id = user['id']
            user_email = user['email']
            
            # Progress log every 10 users
            if i % 10 == 0:
                print(f"   📊 Progress: {i}/50 users processed...")
                
            # Get recordings for the last 25 days (reduced from 30 for speed)
            from_date = (datetime.now() - timedelta(days=25)).strftime('%Y-%m-%d')
            to_date = datetime.now().strftime('%Y-%m-%d')
            
            recordings_url = f"https://api.zoom.us/v2/users/{user_id}/recordings"
            recordings_params = {
                'from': from_date,
                'to': to_date,
                'page_size': 100  # Reduced page size
            }
            
            try:
                recordings_response = requests.get(recordings_url, headers=headers, params=recordings_params)
                
                if recordings_response.status_code != 200:
                    continue
                    
                recordings_data = recordings_response.json()
                meetings = recordings_data.get('meetings', [])
                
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
                            
                        # Generate the expected filename that would be in Google Drive
                        file_extension = file_info.get('file_extension', '').upper()
                        file_type = file_info.get('file_type', 'unknown')
                        file_size = file_info.get('file_size', 0)
                        
                        # Create timestamp for filename
                        try:
                            meeting_start = datetime.fromisoformat(start_time.replace('Z', '+00:00'))
                            timestamp = meeting_start.strftime('%Y-%m-%d %H:%M')
                        except:
                            timestamp = start_time[:16].replace('T', ' ')
                        
                        # Generate filename matching our upload convention
                        clean_topic = re.sub(r'[^\w\s-]', '', topic).strip()
                        clean_topic = re.sub(r'\s+', ' ', clean_topic)
                        filename = f"{clean_topic} - {timestamp} - {file_type}.{file_extension}"
                        
                        # Check if file exists in Google Drive
                        if file_exists_in_drive(drive_service, filename, target_folder_id):
                            cleanup_stats['already_in_drive'] += 1
                            
                            print(f"   🗑️  Deleting old file: {filename[:50]}...")
                            print(f"       📅 Recording date: {start_time[:10]}")
                            print(f"       👤 User: {user_email}")
                            
                            # Delete from Zoom
                            recording_file_id = file_info.get('id')
                            if delete_zoom_recording(headers, meeting_uuid, recording_file_id):
                                cleanup_stats['deleted_from_zoom'] += 1
                                cleanup_stats['gb_freed'] += file_size / (1024**3)  # Convert to GB
                                print(f"       ✅ Successfully deleted from Zoom")
                            else:
                                cleanup_stats['failed_deletions'] += 1
                                print(f"       ❌ Failed to delete from Zoom")
                                
            except Exception as e:
                print(f"   ⚠️  Error processing user {user_email}: {e}")
                continue
                
        print(f"   ✅ Cleanup completed! Processed {min(len(users), 50)} users")
                
    except Exception as e:
        print(f"   ❌ Cleanup process failed: {e}")
        log_error('cleanup_failed', {'error': str(e)}, e)
        
    return cleanup_stats

def main():
    # Configuration flags
    DELETE_FILES_AFTER_UPLOAD = False  # Set to True to enable trash functionality
    
    print("🌙 DAILY PRODUCTION MIGRATION - FULL MODE")
    print("=" * 40)
    print(f"📅 Date: {datetime.now().strftime('%Y-%m-%d')}")
    print(f"🕐 Time: {datetime.now().strftime('%H:%M:%S EST')}")
    print("🔄 Checking for yesterday's recordings...")
    if DELETE_FILES_AFTER_UPLOAD:
        print("🗑️  TRASH MODE: Files will be moved to Zoom trash after upload")
    else:
        print("💾 SAFE MODE: Files will remain in Zoom (trash disabled)")
    print("🧹 CLEANUP: Old files (19+ days) will be deleted if already in Drive")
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
        
        print("📁 Loading team folders...")
        team_folders = get_team_folders(drive_service, target_folder_id)
        print(f"📊 Found {len(team_folders)} team member folders")
        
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
        
        # Process all users
        for i, user in enumerate(users, 1):
            user_email = user.get('email', '')
            user_display_name = user.get('display_name', user_email)
            
            # Progress update every 20 users
            if i % 20 == 0:
                print(f"📧 Progress: {i}/{len(users)} users checked... ({datetime.now().strftime('%H:%M:%S')})")
            
            # Get recordings for this user
            meetings = get_user_recordings(headers, user['id'], from_date, to_date)
            
            if not meetings:
                continue
            
            users_with_recordings += 1
            print(f"📧 User {i}/{len(users)}: {user_display_name} ({len(meetings)} meetings)")
            
            # Find or create team member folder
            team_folder_id = team_folders.get(user_display_name)
            if not team_folder_id:
                print(f"      📁 Creating team folder for: {user_display_name}")
                team_folder_id = create_folder(drive_service, user_display_name, target_folder_id)
                if team_folder_id:
                    team_folders[user_display_name] = team_folder_id
                    print(f"      ✅ Created team folder: {user_display_name}")
                else:
                    print(f"      ❌ Failed to create team folder: {user_display_name}")
                    meetings_skipped += len(meetings)
                    skip_reasons['folder_creation_failed'] += len(meetings)
                    processing_errors += 1
                    continue
            
            # Process each meeting
            for meeting in meetings:
                meeting_uuid = meeting.get('uuid', '')
                meeting_topic = meeting.get('topic', 'Unknown Topic')
                meeting_start = meeting.get('start_time', '')
                
                # Create folder name with timestamp at the end (keeping original format)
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
                            # Upload to Google Drive
                            file_id = upload_file_to_drive(drive_service, download_url, filename, meeting_folder_id, headers)
                            
                            if file_id:
                                files_uploaded += 1
                                print(f"         ✅ Uploaded successfully")
                                
                                # Delete from Zoom if enabled
                                if DELETE_FILES_AFTER_UPLOAD:
                                    recording_file_id = recording_file.get('id')
                                    if delete_zoom_recording(headers, meeting_uuid, recording_file_id):
                                        files_deleted += 1
                                        gb_deleted += file_size_mb / 1024  # Convert to GB
                                        print(f"         🗑️  Moved to Zoom trash")
                                    else:
                                        print(f"         ⚠️  Failed to move to trash")
                                        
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
        
        # Run cleanup for old recordings
        cleanup_stats = cleanup_old_zoom_recordings(headers, drive_service, target_folder_id, days_threshold=19)
        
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
        
        # Cleanup statistics
        if cleanup_stats['total_checked'] > 0:
            print(f"\n🧹 CLEANUP STATISTICS:")
            print(f"   📊 Total recordings checked: {cleanup_stats['total_checked']}")
            print(f"   📅 Old recordings (>19 days): {cleanup_stats['old_recordings']}")
            print(f"   ✅ Found in Google Drive: {cleanup_stats['already_in_drive']}")
            print(f"   🗑️  Deleted from Zoom: {cleanup_stats['deleted_from_zoom']}")
            print(f"   💾 Space freed: {cleanup_stats['gb_freed']:.2f} GB")
            if cleanup_stats['failed_deletions'] > 0:
                print(f"   ❌ Failed deletions: {cleanup_stats['failed_deletions']}")
        
        print(f"   ⏱️  Duration: {duration.seconds//60}m {duration.seconds%60}s")
        print(f"   🔗 View: https://drive.google.com/drive/folders/1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb")
        
        # Send completion notification
        if files_uploaded > 0:
            skip_details = f"  ◦ Already exists: {skip_reasons['already_exists']}\n  ◦ Still processing: {skip_reasons['still_processing']}\n  ◦ No files: {skip_reasons['no_files']}\n  ◦ Folder creation failed: {skip_reasons['folder_creation_failed']}"
            
            # Add cleanup statistics if any files were processed
            cleanup_details = ""
            if cleanup_stats['total_checked'] > 0:
                cleanup_details = f"\n\n🧹 *Cleanup (19+ days old):*\n• Old recordings deleted: {cleanup_stats['deleted_from_zoom']}\n• Space freed: {cleanup_stats['gb_freed']:.2f} GB"
                if cleanup_stats['failed_deletions'] > 0:
                    cleanup_details += f"\n• Failed deletions: {cleanup_stats['failed_deletions']}"
            
            if DELETE_FILES_AFTER_UPLOAD:
                send_slack_notification(f"✅ *Daily Migration Completed!*\n\n📊 *Results for {from_date}:*\n• Files uploaded: {files_uploaded}\n• Files moved to Zoom trash: {files_deleted}\n• GB moved to trash: {gb_deleted:.2f} GB\n• Users with recordings: {users_with_recordings}\n• Meetings skipped: {meetings_skipped}\n{skip_details}\n• Processing errors: {processing_errors}\n• Duration: {duration.seconds//60}m {duration.seconds%60}s{cleanup_details}\n\n🔗 [View Files](https://drive.google.com/drive/folders/1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb)", attach_logs=(processing_errors > 0), errors_count=processing_errors)
            else:
                send_slack_notification(f"✅ *Daily Migration Completed!*\n\n📊 *Results for {from_date}:*\n• Files uploaded: {files_uploaded}\n• Files kept in Zoom: {files_uploaded}\n• Users with recordings: {users_with_recordings}\n• Meetings skipped: {meetings_skipped}\n{skip_details}\n• Processing errors: {processing_errors}\n• Duration: {duration.seconds//60}m {duration.seconds%60}s{cleanup_details}\n\n💾 *Safe mode: Files remain in Zoom*\n🔗 [View Files](https://drive.google.com/drive/folders/1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb)", attach_logs=(processing_errors > 0), errors_count=processing_errors)
        else:
            skip_details = f"  ◦ Already exists: {skip_reasons['already_exists']}\n  ◦ Still processing: {skip_reasons['still_processing']}\n  ◦ No files: {skip_reasons['no_files']}\n  ◦ Folder creation failed: {skip_reasons['folder_creation_failed']}"
            
            # Add cleanup statistics even when no new files
            cleanup_details = ""
            if cleanup_stats['total_checked'] > 0:
                cleanup_details = f"\n\n🧹 *Cleanup (19+ days old):*\n• Old recordings deleted: {cleanup_stats['deleted_from_zoom']}\n• Space freed: {cleanup_stats['gb_freed']:.2f} GB"
                if cleanup_stats['failed_deletions'] > 0:
                    cleanup_details += f"\n• Failed deletions: {cleanup_stats['failed_deletions']}"
            
            send_slack_notification(f"ℹ️ *Daily Migration - No New Files*\n\n📊 *Results for {from_date}:*\n• No new recordings found\n• Users checked: {len(users)}\n• Meetings skipped: {meetings_skipped}\n{skip_details}\n• Duration: {duration.seconds//60}m {duration.seconds%60}s{cleanup_details}", attach_logs=(processing_errors > 0), errors_count=processing_errors)
        
        return 0
        
    except Exception as e:
        error_msg = f"🚨 Daily migration failed with error: {str(e)}"
        print(error_msg)
        send_slack_notification(f"🚨 *Daily Migration Failed*\n\nError: {str(e)}", is_error=True, attach_logs=True, errors_count=1)
        return 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)