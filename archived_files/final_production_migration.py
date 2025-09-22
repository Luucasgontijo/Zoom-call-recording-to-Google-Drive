#!/usr/bin/env python3
"""
Final Production Migration - Actually Upload Files
Fast and efficient with proper folder structure
"""

import os
import requests
from pathlib import Path
from dotenv import load_dotenv
from datetime import datetime, timedelta
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
import time
import tempfile

def get_team_folders_fast(drive_service, folder_id):
    """Quick scan of team member folders only"""
    print("🔍 Quick scan of team member folders...")
    
    team_folders = {}
    try:
        query = f"parents in '{folder_id}' and mimeType='application/vnd.google-apps.folder'"
        results = drive_service.files().list(
            q=query,
            pageSize=100,
            fields="files(id, name)"
        ).execute()
        
        folders = results.get('files', [])
        print(f"✅ Found {len(folders)} team folders")
        
        for folder in folders:
            team_folders[folder['name']] = {
                'id': folder['id'],
                'meetings': set()
            }
            
        return team_folders
        
    except Exception as e:
        print(f"❌ Error scanning folders: {e}")
        return {}

def format_user_name(email):
    """Convert email to team member name"""
    name_part = email.split('@')[0]
    return name_part.replace('.', ' ').title()

def create_meeting_name(meeting_topic, meeting_start_time):
    """Create meeting folder name"""
    clean_topic = meeting_topic.strip()
    return f"{clean_topic} - {meeting_start_time}"

def get_or_create_team_folder(drive_service, user_name, parent_folder_id, existing_folders):
    """Get existing team folder or create new one"""
    if user_name in existing_folders:
        print(f"   📁 Using existing folder: {user_name}")
        return existing_folders[user_name]['id']
    
    folder_metadata = {
        'name': user_name,
        'parents': [parent_folder_id],
        'mimeType': 'application/vnd.google-apps.folder'
    }
    
    folder = drive_service.files().create(body=folder_metadata).execute()
    folder_id = folder.get('id')
    
    print(f"   📁 Created team folder: {user_name}")
    return folder_id

def check_meeting_exists(drive_service, team_folder_id, meeting_name):
    """Check if specific meeting folder exists"""
    try:
        query = f"parents in '{team_folder_id}' and name='{meeting_name}' and mimeType='application/vnd.google-apps.folder'"
        results = drive_service.files().list(
            q=query,
            pageSize=1,
            fields="files(id)"
        ).execute()
        
        return len(results.get('files', [])) > 0
    except:
        return False

def create_meeting_folder(drive_service, meeting_name, team_folder_id):
    """Create meeting folder inside team member folder"""
    folder_metadata = {
        'name': meeting_name,
        'parents': [team_folder_id],
        'mimeType': 'application/vnd.google-apps.folder'
    }
    
    folder = drive_service.files().create(body=folder_metadata).execute()
    return folder.get('id')

def upload_file_to_drive(drive_service, file_url, file_name, folder_id, zoom_headers):
    """Download from Zoom and upload to Google Drive"""
    try:
        print(f"         📥 Downloading {file_name}...")
        
        response = requests.get(file_url, headers=zoom_headers, stream=True, timeout=30)
        response.raise_for_status()
        
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            for chunk in response.iter_content(chunk_size=8192):
                temp_file.write(chunk)
            temp_path = temp_file.name
        
        print(f"         📤 Uploading to Google Drive...")
        
        file_metadata = {
            'name': file_name,
            'parents': [folder_id]
        }
        
        media = MediaFileUpload(temp_path, resumable=True)
        file = drive_service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id'
        ).execute()
        
        os.unlink(temp_path)
        print(f"         ✅ Uploaded: {file_name}")
        return True
        
    except Exception as e:
        print(f"         ❌ Upload failed: {e}")
        if 'temp_path' in locals():
            try:
                os.unlink(temp_path)
            except:
                pass
        return False

def main():
    print("🚀 FINAL PRODUCTION MIGRATION")
    print("=" * 35)
    print("⚠️  This will actually upload files!")
    
    # Load config
    load_dotenv('config/.env')
    
    # Safety check
    deletion_disabled = os.getenv('DISABLE_ZOOM_DELETION', 'true').lower() == 'true'
    if not deletion_disabled:
        print("⚠️  WARNING: Zoom deletion is ENABLED!")
        response = input("Continue? (y/N): ")
        if response.lower() != 'y':
            return
    else:
        print("✅ Safe mode: Files will NOT be deleted from Zoom")
    
    # Get Zoom token
    print("\n🔐 Authenticating with Zoom...")
    auth_response = requests.post('https://zoom.us/oauth/token', {
        'grant_type': 'account_credentials',
        'account_id': os.getenv('ZOOM_ACCOUNT_ID')
    }, auth=(os.getenv('ZOOM_CLIENT_ID'), os.getenv('ZOOM_CLIENT_SECRET')))
    
    zoom_token = auth_response.json()['access_token']
    zoom_headers = {'Authorization': f'Bearer {zoom_token}'}
    
    # Setup Google Drive
    print("🔐 Setting up Google Drive...")
    credentials = service_account.Credentials.from_service_account_file(
        'config/google_drive_credentials.json',
        scopes=['https://www.googleapis.com/auth/drive']
    )
    
    delegated_credentials = credentials.with_subject('lucas.gontijo@warriorbabe.com')
    drive_service = build('drive', 'v3', credentials=delegated_credentials)
    
    folder_id = "1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb"
    
    # Quick scan
    existing_structure = get_team_folders_fast(drive_service, folder_id)
    
    # Get users (first 3 for production test)
    print(f"\n👥 Getting users...")
    users_response = requests.get('https://api.zoom.us/v2/users', 
                                 headers=zoom_headers, 
                                 params={'status': 'active', 'page_size': 3})
    users = users_response.json().get('users', [])
    
    # Date range - today since 5am
    today = datetime.now()
    start_date = today.replace(hour=5, minute=0, second=0)
    
    print(f"📅 Processing recordings from {start_date.strftime('%H:%M')} today")
    
    uploaded_count = 0
    skipped_count = 0
    
    for i, user in enumerate(users):
        email = user.get('email', 'Unknown')
        user_name = format_user_name(email)
        
        print(f"\n📧 User {i+1}/{len(users)}: {user_name}")
        
        recordings_response = requests.get(
            f"https://api.zoom.us/v2/users/{user['id']}/recordings",
            headers=zoom_headers,
            params={
                'from': start_date.strftime('%Y-%m-%d'),
                'to': today.strftime('%Y-%m-%d'),
                'page_size': 10
            }
        )
        
        if recordings_response.status_code == 200:
            meetings = recordings_response.json().get('meetings', [])
            
            if meetings:
                team_folder_id = get_or_create_team_folder(
                    drive_service, user_name, folder_id, existing_structure
                )
                
                for meeting in meetings:
                    meeting_topic = meeting.get('topic', 'Untitled')
                    meeting_start_time = meeting.get('start_time', '')
                    recording_files = meeting.get('recording_files', [])
                    
                    if not recording_files:
                        continue
                    
                    meeting_name = create_meeting_name(meeting_topic, meeting_start_time)
                    
                    print(f"      📁 {meeting_topic}")
                    
                    if check_meeting_exists(drive_service, team_folder_id, meeting_name):
                        skipped_count += 1
                        print(f"         ⏭️  SKIP: Already exists")
                        continue
                    
                    print(f"         ✅ NEW: Creating folder and uploading {len(recording_files)} files")
                    
                    try:
                        # Create meeting folder
                        meeting_folder_id = create_meeting_folder(
                            drive_service, meeting_name, team_folder_id
                        )
                        
                        # Upload files
                        for file in recording_files:
                            if file.get('download_url'):
                                file_name = file.get('file_name', 'unknown')
                                file_url = file.get('download_url')
                                
                                if upload_file_to_drive(drive_service, file_url, file_name, meeting_folder_id, zoom_headers):
                                    uploaded_count += 1
                        
                        print(f"         🎉 Meeting completed!")
                        
                    except Exception as e:
                        print(f"         ❌ Error: {e}")
            else:
                print(f"   📭 No recordings found")
        
        time.sleep(1)
    
    print(f"\n🎉 PRODUCTION MIGRATION COMPLETED!")
    print(f"   📤 Files uploaded: {uploaded_count}")
    print(f"   ⏭️  Meetings skipped: {skipped_count}")
    print(f"   🔗 View: https://drive.google.com/drive/folders/{folder_id}")

if __name__ == "__main__":
    main()
