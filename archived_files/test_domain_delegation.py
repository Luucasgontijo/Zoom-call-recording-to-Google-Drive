#!/usr/bin/env python3
"""
Test domain-wide delegation
"""

from google.oauth2 import service_account
from googleapiclient.discovery import build
import os
from dotenv import load_dotenv

def main():
    load_dotenv('config/.env')
    
    # Create credentials with domain-wide delegation
    credentials = service_account.Credentials.from_service_account_file(
        'config/google_drive_credentials.json',
        scopes=['https://www.googleapis.com/auth/drive']
    )
    
    # Delegate to your user account
    admin_email = input("Enter your Google Workspace email: ")
    delegated_credentials = credentials.with_subject(admin_email)
    
    service = build('drive', 'v3', credentials=delegated_credentials)
    
    # Test access to your folder
    folder_id = "1NhT1bmN2qw4PPKe2Ph2SRfs5cm8dVeNb"
    
    try:
        folder_info = service.files().get(fileId=folder_id).execute()
        print(f"✅ Success! Can access folder: {folder_info['name']}")
        print(f"🎯 Domain-wide delegation is working!")
        
        # Test creating a test folder
        test_folder = {
            'name': 'Domain Delegation Test',
            'parents': [folder_id],
            'mimeType': 'application/vnd.google-apps.folder'
        }
        
        created = service.files().create(body=test_folder).execute()
        print(f"✅ Test folder created: {created['id']}")
        
        # Clean up test folder
        service.files().delete(fileId=created['id']).execute()
        print(f"✅ Test folder deleted - everything works!")
        
    except Exception as e:
        print(f"❌ Domain delegation not working yet: {e}")
        print(f"💡 Ask admin to verify the setup")

if __name__ == "__main__":
    main()
