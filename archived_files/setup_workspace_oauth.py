#!/usr/bin/env python3
"""
Google Workspace OAuth Setup
This script helps you set up OAuth credentials for Google Workspace.
"""

import os
import json
import shutil
from pathlib import Path

def setup_workspace_oauth():
    """Setup OAuth for Google Workspace account."""
    print("🏢 Google Workspace OAuth Setup")
    print("=" * 40)
    
    config_dir = Path(__file__).parent / "config"
    
    print("\n📝 Please provide the path to your NEW Google Workspace OAuth JSON file:")
    print("   (Download from Google Cloud Console → APIs & Services → Credentials)")
    
    while True:
        json_path = input("\nWorkspace OAuth JSON file path: ").strip().strip('"').strip("'")
        
        if not json_path:
            print("❌ Please provide a file path")
            continue
            
        json_file = Path(json_path)
        
        if not json_file.exists():
            print(f"❌ File not found: {json_file}")
            continue
            
        try:
            with open(json_file, 'r') as f:
                creds_data = json.load(f)
                
            client_info = creds_data.get('installed') or creds_data.get('web')
            if not client_info:
                print("❌ Invalid OAuth client JSON structure")
                continue
                
            print("✅ Valid Google Workspace OAuth client JSON file")
            break
            
        except Exception as e:
            print(f"❌ Error reading file: {e}")
            continue
    
    # Backup old OAuth file
    old_oauth = config_dir / "oauth_credentials.json"
    if old_oauth.exists():
        backup_path = config_dir / "oauth_credentials_old.json"
        shutil.copy2(old_oauth, backup_path)
        print(f"✅ Backed up old OAuth file to: {backup_path}")
    
    # Copy new OAuth file
    new_oauth_path = config_dir / "oauth_credentials.json"
    shutil.copy2(json_file, new_oauth_path)
    os.chmod(new_oauth_path, 0o600)
    print(f"✅ New Workspace OAuth credentials saved to: {new_oauth_path}")
    
    # Remove old token file (will need to re-authorize)
    old_token = config_dir / "drive_token.json"
    if old_token.exists():
        backup_token = config_dir / "drive_token_old.json"
        shutil.move(old_token, backup_token)
        print(f"✅ Moved old token to: {backup_token}")
        print("   You'll need to re-authorize with the new Workspace account")
    
    # Ask for new folder ID
    print("\n📁 Google Drive Folder Setup")
    print("============================")
    print("1. Go to Google Drive with your Workspace account")
    print("2. Create a folder for Zoom recordings (or use existing)")
    print("3. Copy the folder ID from the URL")
    print("   Example: https://drive.google.com/drive/folders/YOUR_FOLDER_ID")
    
    while True:
        folder_id = input("\nEnter your Google Drive folder ID: ").strip()
        if folder_id:
            break
        print("❌ Please enter a folder ID")
    
    # Update .env file
    env_file = config_dir / ".env"
    if env_file.exists():
        with open(env_file, 'r') as f:
            env_lines = f.readlines()
        
        # Update folder ID
        for i, line in enumerate(env_lines):
            if line.strip().startswith("GOOGLE_DRIVE_FOLDER_ID="):
                env_lines[i] = f"GOOGLE_DRIVE_FOLDER_ID={folder_id}\n"
                break
        
        with open(env_file, 'w') as f:
            f.writelines(env_lines)
        
        print(f"✅ Updated .env file with new folder ID: {folder_id}")
    
    print("\n" + "=" * 40)
    print("🎉 Google Workspace Setup Complete!")
    print("=" * 40)
    print("✅ New OAuth credentials configured")
    print("✅ Google Drive folder ID updated")
    print("✅ Old credentials backed up")
    
    print("\n📝 Next steps:")
    print("1. Test the new setup: python3 test_google_drive_oauth.py")
    print("2. You'll need to authorize with your Workspace account")
    print("3. Once authorized, run a test migration")
    
    return True

if __name__ == "__main__":
    try:
        setup_workspace_oauth()
    except KeyboardInterrupt:
        print("\n❌ Setup cancelled by user")
    except Exception as e:
        print(f"\n❌ Setup failed: {e}")