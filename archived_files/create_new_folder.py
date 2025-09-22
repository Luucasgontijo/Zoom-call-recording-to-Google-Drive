#!/usr/bin/env python3
"""
Create new folder with service account (automatic permissions)
"""

from google.oauth2 import service_account
from googleapiclient.discovery import build
import os
from dotenv import load_dotenv

def main():
    load_dotenv('config/.env')
    
    credentials = service_account.Credentials.from_service_account_file(
        'config/google_drive_credentials.json',
        scopes=['https://www.googleapis.com/auth/drive']
    )
    
    service = build('drive', 'v3', credentials=credentials)
    
    # Create new folder with service account
    folder_metadata = {
        'name': 'Zoom Recordings - Production',
        'mimeType': 'application/vnd.google-apps.folder'
    }
    
    folder = service.files().create(body=folder_metadata).execute()
    new_folder_id = folder.get('id')
    
    print(f"✅ Created new folder with automatic permissions!")
    print(f"📁 Folder name: Zoom Recordings - Production")
    print(f"🆔 Folder ID: {new_folder_id}")
    print(f"🔗 Link: https://drive.google.com/drive/folders/{new_folder_id}")
    
    # Update .env file
    env_file = 'config/.env'
    with open(env_file, 'r') as f:
        content = f.read()
    
    # Replace the folder ID
    updated_content = content.replace(
        'GOOGLE_DRIVE_FOLDER_ID=1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb',
        f'GOOGLE_DRIVE_FOLDER_ID={new_folder_id}'
    )
    
    with open(env_file, 'w') as f:
        f.write(updated_content)
    
    print(f"✅ Updated .env file with new folder ID")
    print(f"🎯 Ready to run migration!")

if __name__ == "__main__":
    main()
