#!/usr/bin/env python3
"""
Fix Google Drive folder permissions
"""

from google.oauth2 import service_account
from googleapiclient.discovery import build
import os
from dotenv import load_dotenv

def main():
    load_dotenv('config/.env')
    
    # Use service account credentials
    credentials = service_account.Credentials.from_service_account_file(
        'config/google_drive_credentials.json',
        scopes=['https://www.googleapis.com/auth/drive']
    )
    
    service = build('drive', 'v3', credentials=credentials)
    folder_id = os.getenv('GOOGLE_DRIVE_FOLDER_ID')
    service_account_email = os.getenv('GOOGLE_DRIVE_SERVICE_ACCOUNT_EMAIL')
    
    print(f"🔧 Adding permissions to folder: {folder_id}")
    print(f"📧 Service account: {service_account_email}")
    
    # Add service account as editor to the folder
    permission = {
        'type': 'user',
        'role': 'writer',
        'emailAddress': service_account_email
    }
    
    try:
        service.permissions().create(
            fileId=folder_id,
            body=permission
        ).execute()
        
        print("✅ Permissions added successfully!")
        print("🎯 Service account now has write access to the folder")
        
    except Exception as e:
        print(f"❌ Error adding permissions: {e}")
        print("💡 You may need to manually share the folder via Google Drive web interface")

if __name__ == "__main__":
    main()
