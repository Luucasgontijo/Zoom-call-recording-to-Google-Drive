#!/usr/bin/env python3
"""
Simple Zoom to Google Drive Migration
Uses service account and direct API calls
"""

import os
import requests
from pathlib import Path
from dotenv import load_dotenv
from datetime import datetime, timedelta
from google.oauth2 import service_account
from googleapiclient.discovery import build

def main():
    print("🚀 Zoom to Google Drive Migration")
    print("=" * 40)
    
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
    
    # Get target folder
    folder_id = os.getenv('GOOGLE_DRIVE_FOLDER_ID')
    
    print(f"✅ Ready to migrate to folder: {folder_id}")
    print(f"🔗 View at: https://drive.google.com/drive/folders/{folder_id}")
    
    # Ask for confirmation
    print("\n⚠️  This will copy files from Zoom to Google Drive")
    response = input("Continue? (y/N): ")
    if response.lower() != 'y':
        print("❌ Migration cancelled")
        return
    
    print("\n🔍 Discovering recordings...")
    # Your migration logic here
    
if __name__ == "__main__":
    main()
