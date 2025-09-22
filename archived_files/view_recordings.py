#!/usr/bin/env python3
"""
View All Zoom Recordings - Discovery Only
No migration, just shows what recordings exist
"""

import os
import requests
from dotenv import load_dotenv
from datetime import datetime, timedelta
import time

def main():
    print("🔍 Zoom Recordings Discovery Report")
    print("=" * 45)
    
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
    
    # Date range - last 6 months to get more recordings
    end_date = datetime.now()
    start_date = end_date - timedelta(days=180)
    
    print(f"📅 Scanning recordings from {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}")
    print(f"⏱️  This will take a few minutes for {len(all_users)} users...")
    
    total_recordings = 0
    total_files = 0
    total_size_gb = 0
    users_with_recordings = 0
    recording_details = []
    
    print("\n" + "="*80)
    print("USER SCAN RESULTS")
    print("="*80)
    
    for i, user in enumerate(all_users):
        email = user.get('email', 'Unknown')
        
        # Progress indicator
        if i % 10 == 0:
            print(f"\n📊 Progress: {i}/{len(all_users)} users scanned...")
        
        # Get recordings for this user
        recordings_response = requests.get(
            f"https://api.zoom.us/v2/users/{user['id']}/recordings",
            headers=zoom_headers,
            params={
                'from': start_date.strftime('%Y-%m-%d'),
                'to': end_date.strftime('%Y-%m-%d'),
                'page_size': 100
            }
        )
        
        if recordings_response.status_code == 200:
            recordings_data = recordings_response.json()
            meetings = recordings_data.get('meetings', [])
            
            if meetings:
                users_with_recordings += 1
                user_files = sum(len(meeting.get('recording_files', [])) for meeting in meetings)
                user_size = sum(
                    sum(file.get('file_size', 0) for file in meeting.get('recording_files', []))
                    for meeting in meetings
                ) / (1024**3)  # Convert to GB
                
                total_recordings += len(meetings)
                total_files += user_files
                total_size_gb += user_size
                
                print(f"📧 {email}: {len(meetings)} meetings, {user_files} files, {user_size:.2f} GB")
                
                # Store details of recordings
                for meeting in meetings:
                    recording_details.append({
                        'user': email,
                        'topic': meeting.get('topic', 'Untitled'),
                        'date': meeting.get('start_time', 'Unknown'),
                        'files': len(meeting.get('recording_files', [])),
                        'size_gb': sum(file.get('file_size', 0) for file in meeting.get('recording_files', [])) / (1024**3)
                    })
        
        # Be nice to the API
        time.sleep(0.2)
    
    print("\n" + "="*80)
    print("FINAL SUMMARY")
    print("="*80)
    print(f"👥 Total users scanned: {len(all_users)}")
    print(f"👥 Users with recordings: {users_with_recordings}")
    print(f"📹 Total recordings: {total_recordings}")
    print(f"📁 Total files: {total_files}")
    print(f"💾 Total size: {total_size_gb:.2f} GB")
    print(f"📊 Average per user: {total_size_gb/users_with_recordings:.2f} GB" if users_with_recordings > 0 else "")
    
    if total_recordings > 0:
        print(f"\n🎯 MIGRATION IMPACT:")
        print(f"   • Files to transfer: {total_files}")
        print(f"   • Data to transfer: {total_size_gb:.2f} GB")
        print(f"   • Estimated transfer time: {total_size_gb*2:.0f}-{total_size_gb*5:.0f} minutes")
        
        print(f"\n📈 TOP 10 LARGEST RECORDINGS:")
        top_recordings = sorted(recording_details, key=lambda x: x['size_gb'], reverse=True)[:10]
        for i, rec in enumerate(top_recordings, 1):
            print(f"   {i}. {rec['user']}: '{rec['topic']}' - {rec['size_gb']:.2f} GB ({rec['files']} files)")
    
    print(f"\n✅ Discovery complete! No files were modified.")

if __name__ == "__main__":
    main()
