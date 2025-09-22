#!/usr/bin/env python3
"""
Production Migration with Domain-Wide Delegation
Uses impersonation to access your Google Drive folder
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

def get_existing_folders(drive_service, folder_id):
    """Get all existing meeting folders in Google Drive"""
    print("🔍 Scanning existing meeting folders...")
    
    existing_folders = set()
    page_token = None
    
    while True:
        try:
            query = f"parents in '{folder_id}' and mimeType='application/vnd.google-apps.folder'"
            results = drive_service.files().list(
                q=query,
                pageSize=1000,
                fields="nextPageToken, files(id, name)",
                pageToken=page_token
            ).execute()
            
            folders = results.get('files', [])
            for folder in folders:
                existing_folders.add(folder['name'])
            
            page_token = results.get('nextPageToken')
            if not page_token:
                break
        except Exception as e:
            print(f"❌ Error: {e}")
            break
    
    print(f"✅ Found {len(existing_folders)} existing folders")
    return existing_folders

def format_user_name(email):
    """Convert email to proper name format"""
    name_part = email.split('@')[0]
    return name_part.replace('.', ' ').title()

def create_folder_name(user_email, meeting_topic, meeting_start_time):
    """Create folder name matching your structure"""
    user_name = format_user_name(user_email)
    clean_topic = meeting_topic.strip()
    return f"{user_name}: {clean_topic} - {meeting_start_time}"

def create_drive_folder(drive_service, folder_name, parent_folder_id):
    """Create a new folder in Google Drive"""
    folder_metadata = {
        'name': folder_name,
        'parents': [parent_folder_id],
        'mimeType': 'application/vnd.google-apps.folder'
    }
    
    folder = drive_service.files().create(body=folder_metadata).execute()
    return folder.get('id')

def upload_file_to_drive(drive_service, file_url, file_name, folder_id, zoom_headers):
    """Download from Zoom and upload to Google Drive"""
    try:
        print(f"      📥 Downloading {file_name}...")
        
        # Download from Zoom
        response = requests.get(file_url, headers=zoom_headers, stream=True)
        response.raise_for_status()
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            for chunk in response.iter_content(chunk_size=8192):
                temp_file.write(chunk)
            temp_path = temp_file.name
        
        print(f"      📤 Uploading to Google Drive...")
        
        # Upload to Google Drive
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
        
        # Clean up temp file
        os.unlink(temp_path)
        
        print(f"      ✅ Uploaded: {file_name}")
        return True
        
    except Exception as e:
        print(f"      ❌ Upload failed: {e}")
        return False

def main():
    print("🚀 PRODUCTION MIGRATION - With Domain Delegation")
    print("=" * 50)
    
    # Load config
    load_dotenv('config/.env')
    
    # Verify safe mode
    deletion_disabled = os.getenv('DISABLE_ZOOM_DELETION', 'true').lower() == 'true'
    print(f"✅ Safe mode: {deletion_disabled}")
    
    # Get Zoom token
    print("\n🔐 Authenticating with Zoom...")
    auth_response = requests.post('https://zoom.us/oauth/token', {
        'grant_type': 'account_credentials',
        'account_id': os.getenv('ZOOM_ACCOUNT_ID')
    }, auth=(os.getenv('ZOOM_CLIENT_ID'), os.getenv('ZOOM_CLIENT_SECRET')))
    
    zoom_token = auth_response.json()['access_token']
    zoom_headers = {'Authorization': f'Bearer {zoom_token}'}
    
    # Setup Google Drive with domain delegation
    print("🔐 Setting up Google Drive with domain delegation...")
    credentials = service_account.Credentials.from_service_account_file(
        'config/google_drive_credentials.json',
        scopes=['https://www.googleapis.com/auth/drive']
    )
    
    # Use domain delegation to impersonate your account
    delegated_credentials = credentials.with_subject('lucas.gontijo@warriorbabe.com')
    drive_service = build('drive', 'v3', credentials=delegated_credentials)
    
    folder_id = "1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb"  # Your original folder
    
    # Get existing folders
    existing_folders = get_existing_folders(drive_service, folder_id)
    
    # Get users (first 5 for production test)
    print(f"\n👥 Getting users...")
    users_response = requests.get('https://api.zoom.us/v2/users', 
                                 headers=zoom_headers, 
                                 params={'status': 'active', 'page_size': 5})
    users = users_response.json().get('users', [])
    
    # Date range - today since 5am
    today = datetime.now()
    start_date = today.replace(hour=5, minute=0, second=0)
    
    print(f"📅 Processing recordings from {start_date.strftime('%H:%M')} onwards today")
    
    uploaded_count = 0
    skipped_count = 0
    
    for i, user in enumerate(users):
        email = user.get('email', 'Unknown')
        print(f"\n📧 User {i+1}: {email}")
        
        # Get recordings
        recordings_response = requests.get(
            f"https://api.zoom.us/v2/users/{user['id']}/recordings",
            headers=zoom_headers,
            params={
                'from': start_date.strftime('%Y-%m-%d'),
                'to': today.strftime('%Y-%m-%d'),
                'page_size': 20
            }
        )
        
        if recordings_response.status_code == 200:
            meetings = recordings_response.json().get('meetings', [])
            
            for meeting in meetings:
                meeting_topic = meeting.get('topic', 'Untitled')
                meeting_start_time = meeting.get('start_time', '')
                recording_files = meeting.get('recording_files', [])
                
                if not recording_files:
                    continue
                
                # Check for duplicates
                folder_name = create_folder_name(email, meeting_topic, meeting_start_time)
                
                if folder_name in existing_folders:
                    skipped_count += 1
                    print(f"   ⏭️  SKIP: {meeting_topic} (folder exists)")
                    continue
                
                print(f"   📁 NEW: {meeting_topic}")
                print(f"      Creating folder: {folder_name}")
                
                # Create folder in Google Drive
                try:
                    new_folder_id = create_drive_folder(drive_service, folder_name, folder_id)
                    print(f"      ✅ Folder created")
                    
                    # Upload files
                    for file in recording_files:
                        if file.get('download_url'):
                            file_name = file.get('file_name', 'unknown')
                            file_url = file.get('download_url')
                            
                            if upload_file_to_drive(drive_service, file_url, file_name, new_folder_id, zoom_headers):
                                uploaded_count += 1
                    
                except Exception as e:
                    print(f"      ❌ Error: {e}")
        
        time.sleep(1)  # Be nice to APIs
    
    print(f"\n🎉 MIGRATION COMPLETED!")
    print(f"   📤 Files uploaded: {uploaded_count}")
    print(f"   ⏭️  Meetings skipped: {skipped_count}")
    print(f"   🔗 View: https://drive.google.com/drive/folders/{folder_id}")

if __name__ == "__main__":
    main()
