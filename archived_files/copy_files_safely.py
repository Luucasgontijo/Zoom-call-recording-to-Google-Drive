#!/usr/bin/env python3
"""
Safe File Copy Script
Copy specific Zoom recordings to Google Drive without deleting from Zoom.
"""

import os
import sys
import requests
import json
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
import base64

def safe_copy_files():
    """Copy specific recordings to Google Drive without deleting from Zoom."""
    print("📁 Safe File Copy to Google Drive")
    print("=" * 50)
    print("✅ This script will ONLY copy files - nothing will be deleted")
    print("=" * 50)
    
    # Load environment variables
    config_dir = Path(__file__).parent / "config"
    env_file = config_dir / ".env"
    load_dotenv(env_file)
    
    # Get Zoom OAuth token
    print("\n🔐 Authenticating with Zoom...")
    try:
        auth_url = 'https://zoom.us/oauth/token'
        credentials = f"{os.getenv('ZOOM_CLIENT_ID')}:{os.getenv('ZOOM_CLIENT_SECRET')}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        
        headers = {
            'Authorization': f'Basic {encoded_credentials}',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        auth_data = {
            'grant_type': 'account_credentials',
            'account_id': os.getenv('ZOOM_ACCOUNT_ID')
        }
        
        response = requests.post(auth_url, data=auth_data, headers=headers, timeout=10)
        token_data = response.json()
        access_token = token_data.get('access_token')
        print("✅ Zoom authenticated successfully")
        
    except Exception as e:
        print(f"❌ Zoom authentication failed: {e}")
        return False
    
    # Get Google Drive service
    print("🔐 Setting up Google Drive...")
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseUpload
        import io
        
        token_file = Path(os.getenv('GOOGLE_DRIVE_TOKEN_FILE', 'config/drive_token.json'))
        if not token_file.is_absolute():
            token_file = Path(__file__).parent / token_file
        
        credentials = Credentials.from_authorized_user_file(
            str(token_file), 
            ['https://www.googleapis.com/auth/drive']
        )
        
        drive_service = build('drive', 'v3', credentials=credentials)
        folder_id = os.getenv('GOOGLE_DRIVE_FOLDER_ID')
        print("✅ Google Drive ready")
        
    except Exception as e:
        print(f"❌ Google Drive setup failed: {e}")
        return False
    
    # Get recent recordings
    print("\n📋 Finding recent recordings...")
    try:
        api_headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        # Get first user
        users_response = requests.get(
            'https://api.zoom.us/v2/users',
            headers=api_headers,
            params={'status': 'active', 'page_size': 1},
            timeout=10
        )
        
        users = users_response.json().get('users', [])
        if not users:
            print("❌ No users found")
            return False
        
        user = users[0]
        print(f"📧 Using user: {user.get('email')}")
        
        # Get recordings
        from datetime import timedelta
        end_date = datetime.now()
        start_date = end_date - timedelta(days=30)
        
        recordings_response = requests.get(
            f"https://api.zoom.us/v2/users/{user['id']}/recordings",
            headers=api_headers,
            params={
                'from': start_date.strftime('%Y-%m-%d'),
                'to': end_date.strftime('%Y-%m-%d'),
                'page_size': 10
            },
            timeout=10
        )
        
        recordings_data = recordings_response.json()
        meetings = recordings_data.get('meetings', [])
        
        if not meetings:
            print("❌ No recordings found")
            return False
        
        print(f"✅ Found {len(meetings)} recordings")
        
    except Exception as e:
        print(f"❌ Failed to get recordings: {e}")
        return False
    
    # Display available recordings and files
    print("\n📋 Available Recordings:")
    all_files = []
    
    for i, meeting in enumerate(meetings):
        files = meeting.get('recording_files', [])
        print(f"\n{i+1}. {meeting.get('topic', 'Untitled')}")
        print(f"   Date: {meeting.get('start_time', 'Unknown')}")
        print(f"   Duration: {meeting.get('duration', 'Unknown')} minutes")
        print(f"   Files ({len(files)}):")
        
        for j, file_info in enumerate(files):
            file_idx = len(all_files)
            all_files.append({
                'meeting': meeting,
                'file': file_info,
                'meeting_idx': i,
                'file_idx': j
            })
            
            file_type = file_info.get('file_type', 'unknown')
            file_size = int(file_info.get('file_size', 0))
            size_mb = file_size / (1024 * 1024)
            
            print(f"     [{file_idx}] {file_type} ({size_mb:.1f} MB)")
    
    # Let user select files to copy
    print(f"\n🎯 Select files to copy (0-{len(all_files)-1}):")
    print("   Enter file numbers separated by commas (e.g., 0,1,3)")
    print("   Or enter 'all' to copy all files")
    print("   Or enter 'q' to quit")
    
    user_input = input("\nYour selection: ").strip()
    
    if user_input.lower() == 'q':
        print("❌ Cancelled by user")
        return False
    
    # Parse selection
    if user_input.lower() == 'all':
        selected_indices = list(range(len(all_files)))
    else:
        try:
            selected_indices = [int(x.strip()) for x in user_input.split(',')]
            # Validate indices
            invalid_indices = [i for i in selected_indices if i < 0 or i >= len(all_files)]
            if invalid_indices:
                print(f"❌ Invalid file indices: {invalid_indices}")
                return False
        except ValueError:
            print("❌ Invalid input format")
            return False
    
    if not selected_indices:
        print("❌ No files selected")
        return False
    
    # Confirm selection
    print(f"\n📋 You selected {len(selected_indices)} files:")
    total_size = 0
    for idx in selected_indices:
        file_info = all_files[idx]
        meeting = file_info['meeting']
        file_data = file_info['file']
        
        file_size = int(file_data.get('file_size', 0))
        total_size += file_size
        size_mb = file_size / (1024 * 1024)
        
        print(f"   • {meeting.get('topic', 'Untitled')} - {file_data.get('file_type', 'unknown')} ({size_mb:.1f} MB)")
    
    total_gb = total_size / (1024 * 1024 * 1024)
    print(f"\nTotal size to copy: {total_gb:.2f} GB")
    
    # Final confirmation
    confirm = input("\n🚀 Proceed with copying these files? (yes/no): ").strip().lower()
    if confirm not in ['yes', 'y']:
        print("❌ Cancelled by user")
        return False
    
    # Copy files
    print("\n🔄 Starting file copy process...")
    print("⚠️  Remember: Files will be COPIED only - nothing deleted from Zoom")
    
    success_count = 0
    
    for i, idx in enumerate(selected_indices):
        file_info = all_files[idx]
        meeting = file_info['meeting']
        file_data = file_info['file']
        
        print(f"\n📁 Processing file {i+1}/{len(selected_indices)}...")
        
        try:
            # Create safe filename
            topic = meeting.get('topic', 'Untitled')
            safe_topic = "".join(c for c in topic if c.isalnum() or c in (' ', '-', '_')).strip()
            
            file_type = file_data.get('file_type', 'unknown')
            file_ext = file_data.get('file_extension', '').lower()
            if not file_ext and file_type.lower() == 'mp4':
                file_ext = 'mp4'
            elif not file_ext and file_type.lower() == 'm4a':
                file_ext = 'm4a'
            
            filename = f"{safe_topic} - {meeting.get('start_time', 'Unknown')} - {file_type}"
            if file_ext:
                filename += f".{file_ext}"
            
            print(f"   📄 File: {filename}")
            
            # Download file from Zoom
            download_url = file_data.get('download_url')
            if not download_url:
                print(f"   ❌ No download URL available")
                continue
            
            print(f"   ⬇️  Downloading from Zoom...")
            
            download_headers = {'Authorization': f'Bearer {access_token}'}
            download_response = requests.get(download_url, headers=download_headers, stream=True, timeout=300)
            
            if download_response.status_code != 200:
                print(f"   ❌ Download failed: {download_response.status_code}")
                continue
            
            # Get content type
            content_type = download_response.headers.get('content-type', 'application/octet-stream')
            
            # Upload to Google Drive
            print(f"   ⬆️  Uploading to Google Drive...")
            
            file_metadata = {
                'name': filename,
                'parents': [folder_id]
            }
            
            # Create media upload from response content
            file_content = download_response.content
            media = MediaIoBaseUpload(
                io.BytesIO(file_content),
                mimetype=content_type,
                resumable=True
            )
            
            # Upload to Drive
            drive_file = drive_service.files().create(
                body=file_metadata,
                media_body=media,
                fields='id,name,size'
            ).execute()
            
            uploaded_size = int(drive_file.get('size', 0))
            uploaded_mb = uploaded_size / (1024 * 1024)
            
            print(f"   ✅ Uploaded successfully!")
            print(f"      Google Drive ID: {drive_file.get('id')}")
            print(f"      Size: {uploaded_mb:.1f} MB")
            
            success_count += 1
            
        except Exception as e:
            print(f"   ❌ Failed to copy file: {e}")
            continue
    
    # Summary
    print("\n" + "=" * 50)
    print("🎉 FILE COPY COMPLETED!")
    print("=" * 50)
    print(f"✅ Successfully copied: {success_count}/{len(selected_indices)} files")
    print(f"✅ Files remain safely in Zoom (nothing deleted)")
    print(f"✅ Files now available in Google Drive")
    
    if success_count < len(selected_indices):
        failed_count = len(selected_indices) - success_count
        print(f"⚠️  {failed_count} files failed to copy (check errors above)")
    
    print(f"\n📁 Files copied to Google Drive folder: wb-test")
    print(f"🔗 Folder ID: {folder_id}")
    
    return success_count > 0

if __name__ == "__main__":
    try:
        success = safe_copy_files()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n❌ Cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)