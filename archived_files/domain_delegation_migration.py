#!/usr/bin/env python3
"""
Domain Delegation Migration - Uses correct email for domain-wide delegation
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

def setup_google_drive():
    """Setup Google Drive API with service account and domain delegation"""
    SCOPES = ['https://www.googleapis.com/auth/drive']
    
    # Use service account with domain-wide delegation
    credentials = service_account.Credentials.from_service_account_file(
        'config/service-account-key.json',
        scopes=SCOPES,
        subject='lucas.gontijo@warriorbabe.com'  # Your correct email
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
                
        print(f"✅ Found {len(folders)} team folders")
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
    # Sanitize folder name - remove problematic characters
    sanitized_name = re.sub(r'[<>:"/\\|?*\']+', '_', name)
    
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
        # Sanitize the search name the same way we sanitize folder creation
        sanitized_search_name = re.sub(r'[<>:"/\\|?*\']+', '_', folder_name)
        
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

def upload_file_to_drive(drive_service, file_data, filename, parent_folder_id):
    """Upload file to Google Drive"""
    # Sanitize filename
    sanitized_filename = re.sub(r'[<>:"/\\|?*\']+', '_', filename)
    
    file_metadata = {
        'name': sanitized_filename,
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

def main():
    print("🚀 DOMAIN DELEGATION MIGRATION")
    print("===================================")
    print("👤 Using lucas.gontijo@warriorbabe.com for domain delegation")
    print("📁 Creating folders in team member structure")
    print("✅ Safe mode: Files will NOT be deleted from Zoom")
    print()
    
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv('.env')
    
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
        print(f"❌ Cannot access target folder: {e}")
        return
    
    print("🔍 Quick scan of team member folders...")
    team_folders = get_team_folders(drive_service, target_folder_id)
    
    print("👥 Getting all users...")
    users = get_all_users(headers)
    print(f"📊 Found {len(users)} total users")
    
    # Check recordings from the last 7 days
    today = datetime.now()
    from_date = (today - timedelta(days=7)).strftime('%Y-%m-%d')
    to_date = today.strftime('%Y-%m-%d')
    
    print(f"📅 Processing recordings from {from_date} to {to_date}")
    print()
    
    files_uploaded = 0
    meetings_skipped = 0
    users_with_recordings = 0
    
    # Check first 10 users
    for i, user in enumerate(users[:10], 1):
        user_email = user.get('email', '')
        user_display_name = user.get('display_name', user_email)
        
        print(f"📧 User {i}/10: {user_display_name}")
        
        # Get recordings for this user
        meetings = get_user_recordings(headers, user['id'], from_date, to_date)
        
        if not meetings:
            print("   📭 No recordings found")
            continue
        
        users_with_recordings += 1
        print(f"   📹 Found {len(meetings)} meetings")
        
        # Find or create team member folder
        team_folder_id = team_folders.get(user_display_name)
        if not team_folder_id:
            try:
                print(f"   📁 Creating new folder: {user_display_name}")
                team_folder_id = create_folder(drive_service, user_display_name, target_folder_id)
                team_folders[user_display_name] = team_folder_id
            except Exception as e:
                print(f"   ❌ Failed to create team folder: {e}")
                continue
        else:
            print(f"   📁 Using existing folder: {user_display_name}")
        
        # Process each meeting
        for meeting in meetings:
            meeting_topic = meeting.get('topic', 'Unknown Meeting')
            meeting_start = meeting.get('start_time', '')
            
            print(f"      📁 {meeting_topic}")
            
            # Check if meeting folder already exists
            meeting_folder_id = folder_exists_simple(drive_service, team_folder_id, meeting_topic)
            
            if meeting_folder_id:
                print(f"         ⏭️  SKIP: Already exists")
                meetings_skipped += 1
                continue
            
            # Check if files are processed
            recording_files = meeting.get('recording_files', [])
            processed_files = [f for f in recording_files if is_file_processed(f)]
            
            if not processed_files:
                print(f"         ⏳ SKIP: Files still processing ({len(recording_files)} total)")
                continue
            
            print(f"         ✅ NEW: Creating folder and uploading {len(processed_files)} processed files")
            
            try:
                # Create meeting folder
                meeting_folder_id = create_folder(drive_service, meeting_topic, team_folder_id)
                
                # Upload each processed file
                for recording_file in processed_files:
                    file_name = recording_file.get('file_name', 'unknown')
                    download_url = recording_file.get('download_url', '')
                    file_size_mb = recording_file.get('file_size', 0) / (1024 * 1024)
                    
                    if not download_url:
                        print(f"         ❌ No download URL for {file_name}")
                        continue
                    
                    print(f"         📥 Downloading {file_name} ({file_size_mb:.1f} MB)...")
                    
                    try:
                        # Download file
                        response = requests.get(download_url, headers=headers)
                        response.raise_for_status()
                        
                        # Upload to Google Drive
                        upload_file_to_drive(drive_service, response.content, file_name, meeting_folder_id)
                        print(f"         ✅ Uploaded: {file_name}")
                        files_uploaded += 1
                        
                    except requests.exceptions.RequestException as e:
                        print(f"         ❌ Upload failed: {e}")
                        continue
                
                print(f"         🎉 Meeting completed!")
                
            except Exception as e:
                print(f"         ❌ Failed to process meeting: {e}")
                continue
        
        print()
    
    print("🎉 DOMAIN DELEGATION MIGRATION COMPLETED!")
    print(f"   📊 Users checked: 10")
    print(f"   👥 Users with recordings: {users_with_recordings}")
    print(f"   📤 Files uploaded: {files_uploaded}")
    print(f"   ⏭️  Meetings skipped: {meetings_skipped}")
    print(f"   🔗 View: https://drive.google.com/drive/folders/1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb")

if __name__ == "__main__":
    main()