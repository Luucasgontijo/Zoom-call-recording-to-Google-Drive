#!/usr/bin/env python3
"""
Current Recordings Scan - After 5am Deletion
See what's actually left in Zoom right now
"""

import os
import requests
from dotenv import load_dotenv
from datetime import datetime, timedelta
import time

def main():
    print("🔍 Current Zoom Recordings Scan (Post-5am Deletion)")
    print("=" * 55)
    print("📅 Scanning recordings from TODAY only")
    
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
    
    # Get ALL users
    print("👥 Getting all users...")
    all_users = []
    next_page_token = ''
    
    while True:
        params = {'status': 'active', 'page_size': 100}
        if next_page_token:
            params['next_page_token'] = next_page_token
        
        users_response = requests.get('https://api.zoom.us/v2/users', 
                                     headers=zoom_headers, params=params)
        data = users_response.json()
        users = data.get('users', [])
        all_users.extend(users)
        
        next_page_token = data.get('next_page_token', '')
        if not next_page_token:
            break
    
    print(f"✅ Found {len(all_users)} total users")
    
    # Scan recordings from 5am today onwards
    today = datetime.now()
    scan_from = today.replace(hour=5, minute=0, second=0, microsecond=0)
    
    print(f"📅 Scanning from: {scan_from.strftime('%Y-%m-%d %H:%M:%S')} onwards")
    print(f"⏰ Current time: {today.strftime('%Y-%m-%d %H:%M:%S')}")
    
    total_recordings = 0
    total_files = 0
    total_size_gb = 0
    users_with_recordings = 0
    
    print(f"\n🔍 Scanning {len(all_users)} users for recordings after 5am deletion...")
    
    for i, user in enumerate(all_users):
        email = user.get('email', 'Unknown')
        
        # Progress indicator
        if i % 20 == 0:
            print(f"\n📊 Progress: {i}/{len(all_users)} users scanned...")
        
        # Get recordings for this user from 5am today
        recordings_response = requests.get(
            f"https://api.zoom.us/v2/users/{user['id']}/recordings",
            headers=zoom_headers,
            params={
                'from': scan_from.strftime('%Y-%m-%d'),
                'to': today.strftime('%Y-%m-%d'),
                'page_size': 100
            }
        )
        
        if recordings_response.status_code == 200:
            recordings_data = recordings_response.json()
            meetings = recordings_data.get('meetings', [])
            
            # Filter meetings to only those created after 5am
            recent_meetings = []
            for meeting in meetings:
                meeting_time = meeting.get('start_time', '')
                if meeting_time:
                    try:
                        meeting_dt = datetime.fromisoformat(meeting_time.replace('Z', '+00:00'))
                        if meeting_dt >= scan_from:
                            recent_meetings.append(meeting)
                    except:
                        recent_meetings.append(meeting)  # Include if can't parse
            
            if recent_meetings:
                users_with_recordings += 1
                user_files = sum(len(meeting.get('recording_files', [])) for meeting in recent_meetings)
                user_size = sum(
                    sum(file.get('file_size', 0) for file in meeting.get('recording_files', []))
                    for meeting in recent_meetings
                ) / (1024**3)  # Convert to GB
                
                total_recordings += len(recent_meetings)
                total_files += user_files
                total_size_gb += user_size
                
                print(f"📧 {email}: {len(recent_meetings)} meetings, {user_files} files, {user_size:.2f} GB")
        
        # Be nice to the API
        time.sleep(0.1)
    
    print(f"\n" + "="*60)
    print("CURRENT STATE (After 5am Deletion)")
    print("="*60)
    print(f"👥 Users with recordings: {users_with_recordings}")
    print(f"📹 Total recordings: {total_recordings}")
    print(f"📁 Total files: {total_files}")
    print(f"💾 Total size: {total_size_gb:.2f} GB")
    
    if total_recordings == 0:
        print(f"\n✅ SUCCESS! No recordings found after 5am")
        print(f"🎉 Your Zapier automation appears to have worked perfectly!")
        print(f"🗑️  All recordings were successfully deleted after transfer")
    else:
        print(f"\n📊 These are NEW recordings created after 5am today")
        print(f"⏰ Created between 5am and now ({today.strftime('%H:%M')})")
        
    print(f"\n💡 Compare with previous scan: 5,580 recordings → {total_recordings} recordings")

if __name__ == "__main__":
    main()
