#!/usr/bin/env python3
"""
Google Drive OAuth API Test
Test Google Drive connectivity using OAuth credentials.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

def test_google_drive_oauth():
    """Test Google Drive API connectivity with OAuth."""
    print("🔍 Testing Google Drive OAuth API Connection...")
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
        'GOOGLE_DRIVE_OAUTH_CREDENTIALS_FILE',
        'GOOGLE_DRIVE_TOKEN_FILE',
        'GOOGLE_DRIVE_FOLDER_ID'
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
                print(f"✅ {var}: {value[:30]}..." if len(value) > 30 else f"✅ {var}: {value}")
    
    # Check OAuth credentials file exists
    oauth_creds_file = Path(os.getenv('GOOGLE_DRIVE_OAUTH_CREDENTIALS_FILE'))
    if not oauth_creds_file.is_absolute():
        oauth_creds_file = Path(__file__).parent / oauth_creds_file
    
    if not oauth_creds_file.exists():
        print(f"❌ OAuth credentials file not found: {oauth_creds_file}")
        return False
    
    print(f"✅ OAuth credentials file found: {oauth_creds_file}")
    
    try:
        # Test Google API imports
        print("\n🔍 Testing Google API imports...")
        from googleapiclient.discovery import build
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        print("✅ Google API libraries imported successfully")
        
        # Define the scope
        SCOPES = ['https://www.googleapis.com/auth/drive']
        
        # Token file path
        token_file = Path(os.getenv('GOOGLE_DRIVE_TOKEN_FILE'))
        if not token_file.is_absolute():
            token_file = Path(__file__).parent / token_file
        
        creds = None
        
        # Load existing token if it exists
        if token_file.exists():
            print("\n🔍 Loading existing OAuth token...")
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
            print("✅ Existing token loaded")
        
        # If there are no (valid) credentials available, let the user log in
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                print("\n🔄 Refreshing expired token...")
                creds.refresh(Request())
                print("✅ Token refreshed successfully")
            else:
                print("\n🔐 Starting OAuth authorization flow...")
                print("📖 This will open a browser window for Google authorization.")
                print("    Please sign in and grant permission to access your Google Drive.")
                
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(oauth_creds_file), SCOPES)
                creds = flow.run_local_server(port=0)
                print("✅ OAuth authorization completed!")
            
            # Save the credentials for the next run
            print(f"💾 Saving token to: {token_file}")
            token_file.parent.mkdir(parents=True, exist_ok=True)
            with open(token_file, 'w') as token:
                token.write(creds.to_json())
            print("✅ Token saved for future use")
        
        # Build Drive service
        print("\n🔍 Building Google Drive service...")
        service = build('drive', 'v3', credentials=creds)
        print("✅ Google Drive service created")
        
        # Test basic API call - get user info
        print("\n🔍 Testing basic API access...")
        about = service.about().get(fields="user(displayName,emailAddress)").execute()
        user = about.get('user', {})
        print(f"✅ Authenticated as: {user.get('displayName')} ({user.get('emailAddress')})")
        
        # Test folder access
        folder_id = os.getenv('GOOGLE_DRIVE_FOLDER_ID')
        print(f"\n🔍 Testing access to folder: {folder_id}")
        
        # Get folder metadata
        folder = service.files().get(fileId=folder_id, fields='id,name,owners').execute()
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
                if size != 'N/A' and size.isdigit():
                    size = f"{int(size) / (1024*1024):.1f} MB"
                print(f"     • {file.get('name')} ({size})")
        
        # Test creating a test file
        print("\n🔍 Testing file creation permissions...")
        test_metadata = {
            'name': 'zoom_migration_oauth_test.txt',
            'parents': [folder_id]
        }
        
        # Create a small test file
        from googleapiclient.http import MediaIoBaseUpload
        import io
        test_content = f"OAuth test file created at {os.environ.get('TZ', 'UTC')} time.\nUser: {user.get('emailAddress')}\nThis file will be deleted automatically."
        media = MediaIoBaseUpload(
            io.BytesIO(test_content.encode()),
            mimetype='text/plain',
            resumable=False
        )
        
        print("   Creating test file...")
        test_file = service.files().create(
            body=test_metadata,
            media_body=media,
            fields='id,name,size'
        ).execute()
        
        print(f"   ✅ Test file created: {test_file.get('name')}")
        print(f"      File ID: {test_file.get('id')}")
        print(f"      Size: {test_file.get('size', 'Unknown')} bytes")
        
        # Delete the test file
        print("   Cleaning up test file...")
        service.files().delete(fileId=test_file.get('id')).execute()
        print("   ✅ Test file deleted successfully")
        
        print("\n🎉 Google Drive OAuth API test completed successfully!")
        print("✅ OAuth authentication working")
        print("✅ Folder access confirmed")
        print("✅ File operations permitted")
        print("✅ Ready for migration!")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Google Drive OAuth API test failed: {e}")
        
        # Provide specific error guidance
        error_str = str(e).lower()
        if 'credentials' in error_str or 'oauth' in error_str:
            print("\n🔍 OAuth Issues:")
            print("   • Check that the OAuth JSON file is valid")
            print("   • Try deleting the token file and re-authorizing")
            print(f"   • Token file: {token_file}")
        elif 'not found' in error_str or '404' in error_str:
            print("\n🔍 Folder Not Found:")
            print("   • Check that the folder ID is correct")
            print("   • Verify the folder exists in your Google Drive")
        elif 'permission' in error_str or '403' in error_str:
            print("\n🔍 Permission Issues:")
            print("   • Make sure you're using the correct Google account")
            print("   • Check that the folder is accessible to your account")
        
        return False

if __name__ == "__main__":
    try:
        success = test_google_drive_oauth()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n❌ Test cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)