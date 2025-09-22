#!/usr/bin/env python3
"""
Fast Migration with Progress Updates
Optimized for large folder structures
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
            pageSize=100,  # Limit to avoid timeout
            fields="files(id, name)"
        ).execute()
        
        folders = results.get('files', [])
        print(f"✅ Found {len(folders)} team folders")
        
        # Only get folder names, not their contents (much faster)
        for folder in folders[:20]:  # Limit to first 20 for speed
            team_folders[folder['name']] = {
                'id': folder['id'],
                'meetings': set()  # We'll check meetings individually when needed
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
    
    # Create new team member folder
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

def main():
    print("🚀 FAST MIGRATION - Optimized Version")
    print("=" * 40)
    
    # Load config
    load_dotenv('config/.env')
    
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
    
    # Quick scan of existing folders
    existing_structure = get_team_folders_fast(drive_service, folder_id)
    
    # Get users (first 3 for fast test)
    print(f"\n👥 Getting users...")
    users_response = requests.get('https://api.zoom.us/v2/users', 
                                 headers=zoom_headers, 
                                 params={'status': 'active', 'page_size': 3})
    users = users_response.json().get('users', [])
    
    # Date range - today since 5am
    today = datetime.now()
    start_date = today.replace(hour=5, minute=0, second=0)
    
    print(f"📅 Processing recordings from {start_date.strftime('%H:%M')} today")
    print(f"⚡ Fast mode: Limited scanning for speed")
    
    uploaded_count = 0
    skipped_count = 0
    
    for i, user in enumerate(users):
        email = user.get('email', 'Unknown')
        user_name = format_user_name(email)
        
        print(f"\n📧 User {i+1}/{len(users)}: {email} → {user_name}")
        
        # Get recordings
        print(f"   🔍 Checking recordings...")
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
            print(f"   📹 Found {len(meetings)} meetings")
            
            if meetings:
                # Get or create team member folder
                team_folder_id = get_or_create_team_folder(
                    drive_service, user_name, folder_id, existing_structure
                )
                
                for j, meeting in enumerate(meetings):
                    meeting_topic = meeting.get('topic', 'Untitled')
                    meeting_start_time = meeting.get('start_time', '')
                    recording_files = meeting.get('recording_files', [])
                    
                    if not recording_files:
                        continue
                    
                    meeting_name = create_meeting_name(meeting_topic, meeting_start_time)
                    
                    print(f"      📁 Meeting {j+1}: {meeting_topic}")
                    
                    # Quick check if meeting exists
                    if check_meeting_exists(drive_service, team_folder_id, meeting_name):
                        skipped_count += 1
                        print(f"         ⏭️  SKIP: Already exists")
                        continue
                    
                    print(f"         ✅ NEW: Will process {len(recording_files)} files")
                    
                    # For now, just count what would be uploaded (remove this to actually upload)
                    uploaded_count += len(recording_files)
                    
                    # TODO: Add actual upload logic here when ready
                    
        else:
            print(f"   ❌ API Error: {recordings_response.status_code}")
        
        time.sleep(0.5)
    
    print(f"\n🎉 FAST SCAN COMPLETED!")
    print(f"   📤 Files that would be uploaded: {uploaded_count}")
    print(f"   ⏭️  Meetings skipped: {skipped_count}")
    print(f"   ⚡ This was a fast scan - add upload logic when ready")

if __name__ == "__main__":
    main()
