#!/usr/bin/env python3
"""
Google Drive API Credentials Setup Helper
=========================================

This script helps you set up Google Drive API credentials for the Zoom migration system.
"""

import os
import json
import sys

def main():
    print("🔧 Google Drive API Credentials Setup")
    print("=" * 50)
    
    # Check if credentials directory exists
    creds_dir = "config/credentials"
    if not os.path.exists(creds_dir):
        os.makedirs(creds_dir)
        print(f"✅ Created directory: {creds_dir}")
    
    # Check for existing credentials
    creds_file = os.path.join(creds_dir, "google_service_account.json")
    
    if os.path.exists(creds_file):
        print(f"📁 Found existing credentials at: {creds_file}")
        response = input("Do you want to replace them? (y/N): ").lower()
        if response != 'y':
            print("Keeping existing credentials.")
            return test_credentials(creds_file)
    
    print("\n📋 Instructions:")
    print("1. Download your Google Service Account JSON file")
    print("2. Place it in the following location:")
    print(f"   {os.path.abspath(creds_file)}")
    print("\n💡 You can either:")
    print("   • Copy/move your downloaded JSON file to the above path")
    print("   • Or drag and drop the file path here")
    
    while True:
        file_path = input("\nEnter the path to your JSON credentials file: ").strip()
        
        if not file_path:
            print("❌ Please provide a file path")
            continue
            
        # Remove quotes if present
        file_path = file_path.strip('"\'')
        
        if not os.path.exists(file_path):
            print(f"❌ File not found: {file_path}")
            continue
            
        try:
            # Validate JSON format
            with open(file_path, 'r') as f:
                creds_data = json.load(f)
            
            # Check if it's a service account file
            if creds_data.get('type') != 'service_account':
                print("❌ This doesn't appear to be a service account JSON file")
                print("   Make sure you downloaded the correct credentials type")
                continue
                
            # Copy to the correct location
            import shutil
            shutil.copy2(file_path, creds_file)
            print(f"✅ Credentials copied to: {creds_file}")
            
            return test_credentials(creds_file)
            
        except json.JSONDecodeError:
            print("❌ Invalid JSON file")
        except Exception as e:
            print(f"❌ Error processing file: {e}")

def test_credentials(creds_file):
    """Test if the credentials work."""
    print("\n🧪 Testing Google Drive API credentials...")
    
    try:
        with open(creds_file, 'r') as f:
            creds_data = json.load(f)
        
        print(f"✅ Service Account Email: {creds_data.get('client_email', 'Unknown')}")
        print(f"✅ Project ID: {creds_data.get('project_id', 'Unknown')}")
        
        # Test import
        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
            
            credentials = service_account.Credentials.from_service_account_file(
                creds_file,
                scopes=['https://www.googleapis.com/auth/drive']
            )
            
            # Try to build the service
            service = build('drive', 'v3', credentials=credentials)
            print("✅ Google Drive API service created successfully")
            
            # Test a simple API call
            try:
                # Get information about the authenticated user
                about = service.about().get(fields="user").execute()
                print("✅ API connection test successful")
                print(f"   Connected as: {about.get('user', {}).get('emailAddress', 'Unknown')}")
            except Exception as e:
                print(f"⚠️  API test failed: {e}")
                print("   This might be normal for service accounts")
            
        except ImportError as e:
            print(f"❌ Missing required packages: {e}")
            print("   Run: pip install google-api-python-client google-auth")
            return False
            
    except Exception as e:
        print(f"❌ Error testing credentials: {e}")
        return False
    
    print("\n✅ Google Drive API credentials are set up!")
    print("\n📝 Next steps:")
    print("1. Update your .env file with the credentials path")
    print("2. Make sure your Google Drive folder is created")
    print("3. Share the target folder with the service account email")
    
    return True

if __name__ == "__main__":
    main()