#!/usr/bin/env python3
"""
Safe Production Migration with Duplicate Detection
Only uploads files that don't already exist in Google Drive
"""

import os
import requests
from pathlib import Path
from dotenv import load_dotenv
from datetime import datetime, timedelta
from google.oauth2 import service_account
from googleapiclient.discovery import build
import time
import hashlib

def get_existing_files(drive_service, folder_id):
    """Get all existing files in the Google Drive folder"""
    print("🔍 Scanning existing files in Google Drive...")
    
    existing_files = {}
    page_token = None
    
    while True:
        try:
            query = f"parents in '{folder_id}'"
            results = drive_service.files().list(
                q=query,
                pageSize=1000,
                fields="nextPageToken, files(id, name, size, parents)",
                pageToken=page_token
            ).execute()
            
            files = results.get('files', [])
            
            for file in files:
                # Use filename and size as duplicate detection key
                file_key = f"{file['name']}_{file.get('size', 0)}"
                existing_files[file_key] = file['id']
            
            page_token = results.get('nextPageToken')
            if not page_token:
                break
                
        except Exception as e:
            print(f"❌ Error scanning existing files: {e}")
            break
    
    print(f"✅ Found {len(existing_files)} existing files in Google Drive")
    return existing_files

def is_duplicate(filename, file_size, existing_files):
    """Check if file already exists in Google Drive"""
    file_key = f"{filename}_{file_size}"
    return file_key in existing_files

def main():
    print("🚀 Safe Production Migration with Duplicate Detection")
    print("=" * 55)
    
    # Load config
    load_dotenv('config/.env')
    
    # Get Zoom token
    print("🔐 Authenticating with Zoom...")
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
    drive_service = build('drive', 'v3', credentials=credentials)
    
    folder_id = os.getenv('GOOGLE_DRIVE_FOLDER_ID')
    print(f"🎯 Target folder: {folder_id}")
    
    # Get existing files to avoid duplicates
    existing_files = get_existing_files(drive_service, folder_id)
    
    # Get users (limit to first 5 for testing)
    print(f"\n👥 Getting users...")
    users_response = requests.get('https://api.zoom.us/v2/users', 
                                 headers=zoom_headers, 
                                 params={'status': 'active', 'page_size': 5})
    users = users_response.json().get('users', [])
    print(f"📧 Testing with first {len(users)} users")
    
    # Date range (last 30 days)
    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)
    
    total_recordings = 0
    total_files = 0
    new_files = 0
    duplicate_files = 0
    
    print(f"\n🔍 Scanning for new recordings...")
    
    for i, user in enumerate(users):
        email = user.get('email', 'Unknown')
        print(f"\n📧 User {i+1}: {email}")
        
        # Get recordings for this user
        recordings_response = requests.get(
            f"https://api.zoom.us/v2/users/{user['id']}/recordings",
            headers=zoom_headers,
            params={
                'from': start_date.strftime('%Y-%m-%d'),
                'to': end_date.strftime('%Y-%m-%d'),
                'page_size': 50
            }
        )
        
        if recordings_response.status_code == 200:
            recordings_data = recordings_response.json()
            meetings = recordings_data.get('meetings', [])
            
            for meeting in meetings:
                meeting_topic = meeting.get('topic', 'Untitled')
                recording_files = meeting.get('recording_files', [])
                
                print(f"   📹 '{meeting_topic}' - {len(recording_files)} files")
                
                for file in recording_files:
                    file_name = file.get('file_name', 'unknown')
                    file_size = file.get('file_size', 0)
                    file_type = file.get('file_type', 'unknown')
                    
                    total_files += 1
                    
                    # Check for duplicates
                    if is_duplicate(file_name, file_size, existing_files):
                        duplicate_files += 1
                        print(f"      ⏭️  SKIP: {file_name} (already exists)")
                    else:
                        new_files += 1
                        print(f"      ✅ NEW: {file_name} ({file_type}, {file_size/1024/1024:.1f} MB)")
        
        time.sleep(0.5)  # Be nice to API
    
    print(f"\n📊 DUPLICATE DETECTION RESULTS:")
    print(f"   • Total files found: {total_files}")
    print(f"   • New files to upload: {new_files}")
    print(f"   • Duplicates skipped: {duplicate_files}")
    print(f"   • Duplicate rate: {duplicate_files/total_files*100:.1f}%")
    
    if new_files == 0:
        print(f"\n✅ No new files to upload - all recordings already in Google Drive!")
        return
    
    print(f"\n⚠️  Ready to upload {new_files} NEW files (skipping {duplicate_files} duplicates)")
    print(f"🎯 Destination: https://drive.google.com/drive/folders/{folder_id}")
    
    response = input(f"\nProceed with uploading {new_files} new files? (y/N): ")
    
    if response.lower() != 'y':
        print("❌ Migration cancelled")
        return
    
    print(f"\n🚀 Starting upload of {new_files} new files...")
    print("💡 This is where actual upload logic would go")
    print("💡 Each file would be checked again before upload")

if __name__ == "__main__":
    main()
