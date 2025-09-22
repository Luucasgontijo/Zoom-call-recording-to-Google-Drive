#!/usr/bin/env python3
"""
Google Drive OAuth Setup Helper
This script helps you configure OAuth credentials for personal Google Drive access.
"""

import os
import json
import shutil
from pathlib import Path

def setup_oauth_credentials():
    """Interactive setup for Google Drive OAuth credentials."""
    print("🔐 Google Drive OAuth Credentials Setup")
    print("=" * 50)
    
    # Get the project directory
    project_dir = Path(__file__).parent
    config_dir = project_dir / "config"
    
    print(f"📁 Project directory: {project_dir}")
    print(f"📁 Config directory: {config_dir}")
    
    # Ask for the OAuth JSON file location
    print("\n📝 Please provide the path to your downloaded OAuth client JSON file:")
    print("   (You can drag and drop the file into this terminal)")
    
    while True:
        json_path = input("\nOAuth JSON file path: ").strip().strip('"').strip("'")
        
        if not json_path:
            print("❌ Please provide a file path")
            continue
            
        json_file = Path(json_path)
        
        if not json_file.exists():
            print(f"❌ File not found: {json_file}")
            continue
            
        if not json_file.suffix.lower() == '.json':
            print("❌ File must be a .json file")
            continue
            
        # Try to parse the JSON to validate it
        try:
            with open(json_file, 'r') as f:
                creds_data = json.load(f)
                
            # Validate it's an OAuth client JSON
            if 'installed' not in creds_data and 'web' not in creds_data:
                print("❌ Invalid OAuth client JSON. Should contain 'installed' or 'web' section")
                continue
                
            # Get the client info
            client_info = creds_data.get('installed') or creds_data.get('web')
            if not client_info:
                print("❌ Invalid OAuth client JSON structure")
                continue
                
            required_fields = ['client_id', 'client_secret']
            missing_fields = [field for field in required_fields if field not in client_info]
            
            if missing_fields:
                print(f"❌ Invalid OAuth client JSON. Missing fields: {missing_fields}")
                continue
                
            print("✅ Valid Google OAuth client JSON file")
            break
            
        except json.JSONDecodeError:
            print("❌ Invalid JSON file")
            continue
        except Exception as e:
            print(f"❌ Error reading file: {e}")
            continue
    
    # Copy the file to the config directory
    target_path = config_dir / "oauth_credentials.json"
    
    try:
        shutil.copy2(json_file, target_path)
        print(f"✅ OAuth credentials copied to: {target_path}")
        
        # Set proper permissions (readable only by owner)
        os.chmod(target_path, 0o600)
        print("✅ File permissions set to 600 (owner read/write only)")
        
    except Exception as e:
        print(f"❌ Error copying file: {e}")
        return False
    
    # Extract client info
    client_info = creds_data.get('installed') or creds_data.get('web')
    client_id = client_info['client_id']
    
    print(f"\n🆔 OAuth Client ID: {client_id[:20]}...")
    
    # Update .env file
    env_file = config_dir / ".env"
    
    print(f"\n📝 Updating {env_file}...")
    
    # Read current .env content
    env_lines = []
    if env_file.exists():
        with open(env_file, 'r') as f:
            env_lines = f.readlines()
    
    # Update or add OAuth settings
    oauth_vars = {
        'GOOGLE_DRIVE_OAUTH_CREDENTIALS_FILE': 'config/oauth_credentials.json',
        'GOOGLE_DRIVE_TOKEN_FILE': 'config/drive_token.json'
    }
    
    # Process each variable
    for var_name, var_value in oauth_vars.items():
        # Check if variable already exists
        found = False
        for i, line in enumerate(env_lines):
            if line.strip().startswith(f"{var_name}="):
                env_lines[i] = f"{var_name}={var_value}\n"
                found = True
                break
        
        if not found:
            env_lines.append(f"{var_name}={var_value}\n")
    
    # Comment out the old service account line if it exists
    for i, line in enumerate(env_lines):
        if line.strip().startswith("GOOGLE_DRIVE_CREDENTIALS_FILE="):
            env_lines[i] = f"# {line}"  # Comment it out
            break
    
    # Write updated .env file
    with open(env_file, 'w') as f:
        f.writelines(env_lines)
    
    print("✅ Updated .env file with OAuth settings")
    
    print("\n" + "="*50)
    print("🎉 OAuth Setup Complete!")
    print("="*50)
    print("Your Google Drive API is now configured to use OAuth.")
    print("When you run the migration system, it will:")
    print("1. Open a browser window for Google authorization")
    print("2. Ask you to sign in with your Google account")
    print("3. Request permission to access your Google Drive")
    print("4. Save the authorization for future use")
    print("\nThis is much more secure and allows access to your personal Drive!")
    
    return True

if __name__ == "__main__":
    try:
        setup_oauth_credentials()
        print("\n📝 Next steps:")
        print("   1. Run the Google Drive test: python3 test_google_drive_oauth.py")
        print("   2. Authorize the application when prompted")
        print("   3. Test the full migration system")
    except KeyboardInterrupt:
        print("\n❌ Setup cancelled by user")
    except Exception as e:
        print(f"\n❌ Setup failed: {e}")