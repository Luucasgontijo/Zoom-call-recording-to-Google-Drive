#!/usr/bin/env python3
"""
Google Drive Service Account API Test
Test Google Drive connectivity using service account credentials.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import json

def test_google_drive_service_account():
    """Test Google Drive API connectivity with service account."""
    print("🔍 Testing Google Drive Service Account API Connection...")
    print("=" * 50)
    
    # Load environment variables
    config_dir = Path(__file__).parent / "config"
    env_file = config_dir / ".env"
    
    if not env_file.exists():
        print(f"❌ .env file not found: {env_file}")
        return False
    
    load_dotenv(env_file)
    
    # Check required environment variables
    print("🔍 Checking configuration...")
    required_vars = [
        'GOOGLE_DRIVE_CREDENTIALS_FILE',
    ]
    
    missing_vars = []
    for var in required_vars:
        if not os.getenv(var):
            missing_vars.append(var)
    
    if missing_vars:
        print(f"❌ Missing environment variable{'s' if len(missing_vars) > 1 else ''}: {', '.join(missing_vars)}")
        return False
    
    # Check if credentials file exists
    credentials_file = os.getenv('GOOGLE_DRIVE_CREDENTIALS_FILE')
    credentials_path = Path(credentials_file)
    
    if not credentials_path.is_absolute():
        credentials_path = Path(__file__).parent / credentials_path
    
    if not credentials_path.exists():
        print(f"❌ Google Drive credentials file not found: {credentials_path}")
        return False
    
    print(f"✅ Found credentials file: {credentials_path}")
    
    # Validate credentials file format
    try:
        with open(credentials_path, 'r') as f:
            creds_data = json.load(f)
        
        required_fields = ['type', 'project_id', 'private_key', 'client_email']
        missing_fields = [field for field in required_fields if field not in creds_data]
        
        if missing_fields:
            print(f"❌ Credentials file missing required fields: {', '.join(missing_fields)}")
            return False
        
        if creds_data.get('type') != 'service_account':
            print(f"❌ Expected service account credentials, got: {creds_data.get('type')}")
            return False
        
        print(f"✅ Service account: {creds_data['client_email']}")
        print(f"✅ Project ID: {creds_data['project_id']}")
        
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in credentials file: {e}")
        return False
    except Exception as e:
        print(f"❌ Error reading credentials file: {e}")
        return False
    
    # Test Google Drive API connection
    try:
        print("\n🔍 Testing Google Drive API connection...")
        
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        
        # Create credentials
        credentials = service_account.Credentials.from_service_account_file(
            str(credentials_path),
            scopes=['https://www.googleapis.com/auth/drive']
        )
        
        # Create Drive service
        service = build('drive', 'v3', credentials=credentials)
        
        # Test by getting user info
        about = service.about().get(fields="user").execute()
        user = about.get('user', {})
        
        print(f"✅ Successfully connected to Google Drive!")
        print(f"   User: {user.get('displayName', 'N/A')}")
        print(f"   Email: {user.get('emailAddress', 'N/A')}")
        
        # Test creating a test folder
        print("\n🔍 Testing folder creation...")
        
        folder_metadata = {
            'name': 'Zoom Migration Test Folder',
            'mimeType': 'application/vnd.google-apps.folder'
        }
        
        folder = service.files().create(body=folder_metadata).execute()
        folder_id = folder.get('id')
        
        print(f"✅ Test folder created successfully!")
        print(f"   Folder ID: {folder_id}")
        print(f"   Folder Name: {folder.get('name')}")
        
        # Clean up - delete the test folder
        print("\n🧹 Cleaning up test folder...")
        service.files().delete(fileId=folder_id).execute()
        print("✅ Test folder deleted successfully!")
        
        return True
        
    except ImportError as e:
        print(f"❌ Missing required Python packages: {e}")
        print("💡 Install with: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client")
        return False
    except Exception as e:
        print(f"❌ Google Drive API connection failed: {e}")
        return False

def main():
    """Main test function."""
    try:
        success = test_google_drive_service_account()
        
        if success:
            print("\n🎉 All Google Drive service account tests passed!")
            print("✅ Your system is ready to use Google Drive with the new service account.")
        else:
            print("\n❌ Google Drive service account tests failed!")
            print("🔧 Please check your configuration and try again.")
            
        return success
        
    except KeyboardInterrupt:
        print("\n\n⚠️ Test interrupted by user")
        return False
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)