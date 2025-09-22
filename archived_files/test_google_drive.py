#!/usr/bin/env python3
"""
Google Drive API Test
Test Google Drive connectivity and permissions.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

def test_google_drive_api():
    """Test Google Drive API connectivity."""
    print("🔍 Testing Google Drive API Connection...")
    print("=" * 50)
    
    # Load environment variables
    config_dir = Path(__file__).parent / "config"
    env_file = config_dir / ".env"
    
    if not env_file.exists():
        print(f"❌ .env file not found: {env_file}")
        return False
    
    load_dotenv(env_file)
    
    # Check required environment variables
    required_vars = [
        'GOOGLE_DRIVE_CREDENTIALS_FILE',
        'GOOGLE_DRIVE_FOLDER_ID',
        'GOOGLE_DRIVE_SERVICE_ACCOUNT_EMAIL'
    ]
    
    print("🔍 Checking configuration...")
    for var in required_vars:
        value = os.getenv(var)
        if not value:
            print(f"❌ Missing environment variable: {var}")
            return False
        else:
            if var == 'GOOGLE_DRIVE_FOLDER_ID':
                print(f"✅ {var}: {value}")
            else:
                print(f"✅ {var}: {value[:20]}..." if len(value) > 20 else f"✅ {var}: {value}")
    
    # Check credentials file exists
    creds_file = Path(os.getenv('GOOGLE_DRIVE_CREDENTIALS_FILE'))
    if not creds_file.is_absolute():
        creds_file = Path(__file__).parent / creds_file
    
    if not creds_file.exists():
        print(f"❌ Credentials file not found: {creds_file}")
        return False
    
    print(f"✅ Credentials file found: {creds_file}")
    
    try:
        # Test Google API imports
        print("\n🔍 Testing Google API imports...")
        from googleapiclient.discovery import build
        from google.oauth2 import service_account
        print("✅ Google API libraries imported successfully")
        
        # Load credentials
        print("\n🔍 Loading service account credentials...")
        credentials = service_account.Credentials.from_service_account_file(
            str(creds_file),
            scopes=['https://www.googleapis.com/auth/drive']
        )
        print("✅ Service account credentials loaded")
        
        # Build Drive service
        print("\n🔍 Building Google Drive service...")
        service = build('drive', 'v3', credentials=credentials)
        print("✅ Google Drive service created")
        
        # Test folder access
        folder_id = os.getenv('GOOGLE_DRIVE_FOLDER_ID')
        print(f"\n🔍 Testing access to folder: {folder_id}")
        
        # Get folder metadata
        folder = service.files().get(fileId=folder_id, fields='id,name,permissions').execute()
        print(f"✅ Folder found: '{folder.get('name', 'Unknown')}'")
        print(f"   Folder ID: {folder.get('id')}")
        
        # Test list files in folder
        print("\n🔍 Testing file listing in folder...")
        results = service.files().list(
            q=f"parents in '{folder_id}'",
            pageSize=5,
            fields="nextPageToken, files(id, name, mimeType, size, createdTime)"
        ).execute()
        
        files = results.get('files', [])
        print(f"✅ Successfully listed folder contents")
        print(f"   Found {len(files)} files/folders")
        
        if files:
            print("   Recent items:")
            for file in files[:3]:  # Show first 3 items
                size = file.get('size', 'N/A')
                if size != 'N/A':
                    size = f"{int(size) / (1024*1024):.1f} MB" if size.isdigit() else size
                print(f"     • {file.get('name')} ({size})")
        
        # Test creating a test file (dry run)
        print("\n🔍 Testing file creation permissions...")
        test_metadata = {
            'name': 'zoom_migration_test.txt',
            'parents': [folder_id]
        }
        
        # Create a small test file
        from googleapiclient.http import MediaIoBaseUpload
        import io
        test_content = "This is a test file created by Zoom migration system.\nIt will be deleted automatically."
        media = MediaIoBaseUpload(
            io.BytesIO(test_content.encode()),
            mimetype='text/plain',
            resumable=False
        )
        
        # Note: We'll create and immediately delete to test permissions
        print("   Creating test file...")
        test_file = service.files().create(
            body=test_metadata,
            media_body=media,
            fields='id,name'
        ).execute()
        
        print(f"   ✅ Test file created: {test_file.get('name')}")
        
        # Delete the test file
        print("   Cleaning up test file...")
        service.files().delete(fileId=test_file.get('id')).execute()
        print("   ✅ Test file deleted successfully")
        
        print("\n🎉 Google Drive API test completed successfully!")
        print("✅ Authentication working")
        print("✅ Folder access confirmed")
        print("✅ File operations permitted")
        print("✅ Ready for migration!")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Google Drive API test failed: {e}")
        
        # Provide specific error guidance
        error_str = str(e).lower()
        if 'credentials' in error_str:
            print("\n🔍 Credential Issues:")
            print("   • Check that the JSON file is valid")
            print("   • Verify the service account email is correct")
        elif 'not found' in error_str or '404' in error_str:
            print("\n🔍 Folder Not Found:")
            print("   • Check that the folder ID is correct")
            print("   • Verify the folder is shared with the service account")
            print(f"   • Service account email: {os.getenv('GOOGLE_DRIVE_SERVICE_ACCOUNT_EMAIL')}")
        elif 'permission' in error_str or '403' in error_str:
            print("\n🔍 Permission Issues:")
            print("   • The folder must be shared with the service account as Editor")
            print(f"   • Service account email: {os.getenv('GOOGLE_DRIVE_SERVICE_ACCOUNT_EMAIL')}")
            print("   • Check that the share was completed and accepted")
        
        return False

if __name__ == "__main__":
    try:
        success = test_google_drive_api()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n❌ Test cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)