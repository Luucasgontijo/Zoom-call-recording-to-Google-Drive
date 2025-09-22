#!/usr/bin/env python3
"""
Google Drive Folder Setup
Creates a dedicated folder for Zoom recordings and gets its ID for the .env file
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

def setup_zoom_folder():
    """Create a dedicated folder for Zoom recordings in Google Drive."""
    print("🔍 Setting up Google Drive folder for Zoom recordings...")
    print("=" * 50)
    
    # Load environment variables
    config_dir = Path(__file__).parent / "config"
    env_file = config_dir / ".env"
    load_dotenv(env_file)
    
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        
        # Load service account credentials
        credentials_file = os.getenv('GOOGLE_DRIVE_CREDENTIALS_FILE', 'config/google_drive_credentials.json')
        credentials_path = Path(credentials_file)
        
        if not credentials_path.is_absolute():
            credentials_path = Path(__file__).parent / credentials_path
        
        if not credentials_path.exists():
            print(f"❌ Credentials file not found: {credentials_path}")
            return None
        
        print(f"✅ Using credentials: {credentials_path}")
        
        # Create credentials and service
        credentials = service_account.Credentials.from_service_account_file(
            str(credentials_path),
            scopes=['https://www.googleapis.com/auth/drive']
        )
        
        service = build('drive', 'v3', credentials=credentials)
        
        # Check if folder already exists
        folder_name = "Zoom Recordings"
        print(f"\n🔍 Checking if '{folder_name}' folder already exists...")
        
        existing_folders = service.files().list(
            q=f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder'",
            fields="files(id, name)"
        ).execute()
        
        folders = existing_folders.get('files', [])
        
        if folders:
            folder_id = folders[0]['id']
            print(f"✅ Found existing folder: '{folder_name}' (ID: {folder_id})")
        else:
            # Create the folder
            print(f"📁 Creating new folder: '{folder_name}'...")
            
            folder_metadata = {
                'name': folder_name,
                'mimeType': 'application/vnd.google-apps.folder'
            }
            
            folder = service.files().create(body=folder_metadata).execute()
            folder_id = folder.get('id')
            
            print(f"✅ Folder created successfully!")
            print(f"   Folder Name: {folder_name}")
            print(f"   Folder ID: {folder_id}")
        
        # Update .env file
        print(f"\n🔧 Updating .env file with folder ID...")
        
        # Read current .env content
        env_content = env_file.read_text()
        
        # Update the GOOGLE_DRIVE_FOLDER_ID line
        lines = env_content.split('\n')
        updated_lines = []
        
        for line in lines:
            if line.startswith('GOOGLE_DRIVE_FOLDER_ID='):
                updated_lines.append(f'GOOGLE_DRIVE_FOLDER_ID={folder_id}')
                print(f"✅ Updated: GOOGLE_DRIVE_FOLDER_ID={folder_id}")
            else:
                updated_lines.append(line)
        
        # Write back to file
        env_file.write_text('\n'.join(updated_lines))
        
        print(f"\n🎉 Setup completed successfully!")
        print(f"📁 Zoom recordings will be stored in: '{folder_name}'")
        print(f"🔗 Folder ID: {folder_id}")
        print(f"📝 .env file updated with folder ID")
        
        # Display Google Drive link
        drive_url = f"https://drive.google.com/drive/folders/{folder_id}"
        print(f"🌐 View folder: {drive_url}")
        
        return folder_id
        
    except ImportError as e:
        print(f"❌ Missing required packages: {e}")
        return None
    except Exception as e:
        print(f"❌ Error setting up folder: {e}")
        return None

def main():
    """Main function."""
    try:
        folder_id = setup_zoom_folder()
        return folder_id is not None
    except KeyboardInterrupt:
        print("\n\n⚠️ Setup interrupted by user")
        return False
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)