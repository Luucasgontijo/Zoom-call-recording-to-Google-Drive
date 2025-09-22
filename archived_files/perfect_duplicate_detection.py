#!/usr/bin/env python3
"""
Perfect Duplicate Detection - Based on Your Folder Structure
Uses exact folder naming: "Name: Meeting Topic - 2025-08-31T13:09:44Z"
"""

import os
import requests
from pathlib import Path
from dotenv import load_dotenv
from datetime import datetime, timedelta
from google.oauth2 import service_account
from googleapiclient.discovery import build
import time
import re

def get_existing_folders(drive_service, folder_id):
    """Get all existing meeting folders in Google Drive"""
    print("🔍 Scanning existing meeting folders in Google Drive...")
    
    existing_folders = set()
    page_token = None
    
    while True:
        try:
            # Only get folders (not individual files)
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
            print(f"❌ Error scanning existing folders: {e}")
            break
    
    print(f"✅ Found {len(existing_folders)} existing meeting folders")
    return existing_folders

def format_user_name(email):
    """Convert email to proper name format"""
    # Extract name part before @
    name_part = email.split('@')[0]
    
    # Replace dots with spaces and title case
    name = name_part.replace('.', ' ').title()
    
    # Handle special cases like "Diaz-Harrison"
    name = re.sub(r'(\w+)-(\w+)', r'\1-\2', name)
    
    return name

def create_folder_name(user_email, meeting_topic, meeting_start_time):
    """Create folder name matching your exact structure"""
    user_name = format_user_name(user_email)
    
    # Clean up meeting topic (remove extra spaces, special chars if needed)
    clean_topic = meeting_topic.strip()
    
    # Format: "Name: Meeting Topic - ISO_DateTime"
    folder_name = f"{user_name}: {clean_topic} - {meeting_start_time}"
    
    return folder_name

def is_duplicate_meeting(user_email, meeting_topic, meeting_start_time, existing_folders):
    """Check if meeting folder already exists using exact naming convention"""
    expected_folder_name = create_folder_name(user_email, meeting_topic, meeting_start_time)
    
    return expected_folder_name in existing_folders

def main():
    print("🎯 Perfect Duplicate Detection - Using Your Folder Structure")
    print("=" * 65)
    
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
    
    # Get existing folders using your naming convention
    existing_folders = get_existing_folders(drive_service, folder_id)
    
    # Show sample of existing folder names
    if existing_folders:
        print(f"\n📁 Sample existing folders:")
        for i, folder_name in enumerate(list(existing_folders)[:3]):
            print(f"   {i+1}. {folder_name}")
        print(f"   ... and {len(existing_folders)-3} more")
    
    # Get users (first 5 for testing)
    print(f"\n👥 Getting users...")
    users_response = requests.get('https://api.zoom.us/v2/users', 
                                 headers=zoom_headers, 
                                 params={'status': 'active', 'page_size': 5})
    users = users_response.json().get('users', [])
    print(f"📧 Testing with first {len(users)} users")
    
    # Date range (last 30 days)
    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)
    
    total_meetings_found = 0
    new_meetings = 0
    duplicate_meetings = 0
    
    print(f"\n🔍 Scanning for meetings using folder-based duplicate detection...")
    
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
                # Skip meetings without recording files
                recording_files = meeting.get('recording_files', [])
                if not recording_files:
                    continue
                
                meeting_topic = meeting.get('topic', 'Untitled')
                meeting_start_time = meeting.get('start_time', '')
                
                total_meetings_found += 1
                
                # Create expected folder name
                expected_folder = create_folder_name(email, meeting_topic, meeting_start_time)
                
                # Check for duplicates using folder-based detection
                if is_duplicate_meeting(email, meeting_topic, meeting_start_time, existing_folders):
                    duplicate_meetings += 1
                    print(f"   ⏭️  DUPLICATE: '{meeting_topic}'")
                    print(f"       Folder exists: {expected_folder}")
                else:
                    new_meetings += 1
                    total_files = len(recording_files)
                    total_size = sum(f.get('file_size', 0) for f in recording_files) / (1024**3)
                    
                    print(f"   ✅ NEW: '{meeting_topic}'")
                    print(f"       Would create: {expected_folder}")
                    print(f"       Files: {total_files}, Size: {total_size:.2f} GB")
        
        time.sleep(0.5)  # Be nice to API
    
    print(f"\n📊 FOLDER-BASED DUPLICATE DETECTION RESULTS:")
    print(f"   • Total meetings found: {total_meetings_found}")
    print(f"   • New meetings to upload: {new_meetings}")
    print(f"   • Duplicate meetings skipped: {duplicate_meetings}")
    
    if total_meetings_found > 0:
        print(f"   • Duplicate rate: {duplicate_meetings/total_meetings_found*100:.1f}%")
    
    if new_meetings == 0:
        print(f"\n✅ No new meetings to upload - all exist as folders in Google Drive!")
        return
    
    print(f"\n⚠️  Ready to upload {new_meetings} NEW meetings")
    print(f"📁 Each will create a folder with format: 'Name: Topic - DateTime'")
    print(f"🎯 Destination: https://drive.google.com/drive/folders/{folder_id}")
    
    # Show what would be created
    print(f"\n📋 Example folders that would be created:")
    
    response = input(f"\nProceed with uploading {new_meetings} new meetings? (y/N): ")
    
    if response.lower() != 'y':
        print("❌ Migration cancelled")
        return
    
    print(f"\n🚀 Perfect! This method ensures no duplicates using your exact folder structure!")

if __name__ == "__main__":
    main()
