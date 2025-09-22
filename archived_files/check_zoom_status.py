#!/usr/bin/env python3
"""
Check Zoom Recording Status - Debug 404 Issues
"""

import os
import requests
from dotenv import load_dotenv
from datetime import datetime, timedelta

def main():
    print("🔍 Checking Zoom Recording Status")
    print("=" * 40)
    
    load_dotenv('config/.env')
    
    # Get Zoom token
    auth_response = requests.post('https://zoom.us/oauth/token', {
        'grant_type': 'account_credentials',
        'account_id': os.getenv('ZOOM_ACCOUNT_ID')
    }, auth=(os.getenv('ZOOM_CLIENT_ID'), os.getenv('ZOOM_CLIENT_SECRET')))
    
    zoom_token = auth_response.json()['access_token']
    zoom_headers = {'Authorization': f'Bearer {zoom_token}'}
    
    # Check Christina's recordings specifically
    users_response = requests.get('https://api.zoom.us/v2/users', 
                                 headers=zoom_headers, 
                                 params={'status': 'active', 'page_size': 5})
    users = users_response.json().get('users', [])
    
    today = datetime.now()
    start_date = today.replace(hour=5, minute=0, second=0)
    
    print(f"📅 Checking recordings from {start_date.strftime('%Y-%m-%d %H:%M')} onwards")
    print(f"🕐 Current time: {today.strftime('%Y-%m-%d %H:%M')}")
    
    for user in users[:3]:
        email = user.get('email', 'Unknown')
        if 'christina.similien' not in email.lower():
            continue
            
        print(f"\n👤 Checking: {email}")
        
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
            print(f"📹 Found {len(meetings)} meetings")
            
            for meeting in meetings:
                topic = meeting.get('topic', 'Untitled')
                start_time = meeting.get('start_time', '')
                files = meeting.get('recording_files', [])
                
                print(f"\n📁 Meeting: {topic}")
                print(f"   🕐 Start: {start_time}")
                print(f"   📊 Files: {len(files)}")
                
                for i, file in enumerate(files):
                    file_name = file.get('file_name', 'unknown')
                    file_type = file.get('file_type', 'unknown')
                    file_size = file.get('file_size', 0)
                    download_url = file.get('download_url', '')
                    status = file.get('status', 'unknown')
                    
                    print(f"      📄 File {i+1}: {file_name}")
                    print(f"         Type: {file_type}")
                    print(f"         Size: {file_size/1024/1024:.1f} MB")
                    print(f"         Status: {status}")
                    print(f"         URL exists: {'Yes' if download_url else 'No'}")
                    
                    if download_url:
                        # Test the download URL
                        print(f"         🧪 Testing download URL...")
                        test_response = requests.head(download_url, headers=zoom_headers)
                        print(f"         Response: {test_response.status_code}")
                        
                        if test_response.status_code == 404:
                            print(f"         ❌ File has been deleted/moved")
                        elif test_response.status_code == 200:
                            print(f"         ✅ File is downloadable")
                        else:
                            print(f"         ⚠️  Unexpected status: {test_response.status_code}")
        else:
            print(f"❌ API Error: {recordings_response.status_code}")
    
    print(f"\n💡 If files show 404 errors, they may have been:")
    print(f"   • Already processed by Zapier at 5am")
    print(f"   • Deleted after successful upload")
    print(f"   • Moved to Zoom trash")

if __name__ == "__main__":
    main()
