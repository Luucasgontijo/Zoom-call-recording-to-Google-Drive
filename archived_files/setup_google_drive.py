#!/usr/bin/env python3
"""
Google Drive API Setup Helper
This script helps you configure Google Drive API credentials safely.
"""

import os
import json
import shutil
from pathlib import Path

def setup_google_drive_credentials():
    """Interactive setup for Google Drive API credentials."""
    print("🔐 Google Drive API Credentials Setup")
    print("=" * 50)
    
    # Get the project directory
    project_dir = Path(__file__).parent
    config_dir = project_dir / "config"
    
    print(f"📁 Project directory: {project_dir}")
    print(f"📁 Config directory: {config_dir}")
    
    # Ask for the JSON file location
    print("\n📝 Please provide the path to your downloaded Google Cloud service account JSON file:")
    print("   (You can drag and drop the file into this terminal)")
    
    while True:
        json_path = input("\nJSON file path: ").strip().strip('"').strip("'")
        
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
                
            # Validate it's a service account JSON
            required_fields = ['type', 'project_id', 'private_key_id', 'private_key', 'client_email']
            missing_fields = [field for field in required_fields if field not in creds_data]
            
            if missing_fields:
                print(f"❌ Invalid service account JSON. Missing fields: {missing_fields}")
                continue
                
            if creds_data.get('type') != 'service_account':
                print("❌ JSON file must be a service account credential")
                continue
                
            print("✅ Valid Google Cloud service account JSON file")
            break
            
        except json.JSONDecodeError:
            print("❌ Invalid JSON file")
            continue
        except Exception as e:
            print(f"❌ Error reading file: {e}")
            continue
    
    # Copy the file to the config directory
    target_path = config_dir / "google_drive_credentials.json"
    
    try:
        shutil.copy2(json_file, target_path)
        print(f"✅ Credentials copied to: {target_path}")
        
        # Set proper permissions (readable only by owner)
        os.chmod(target_path, 0o600)
        print("✅ File permissions set to 600 (owner read/write only)")
        
    except Exception as e:
        print(f"❌ Error copying file: {e}")
        return False
    
    # Extract service account email for configuration
    service_account_email = creds_data['client_email']
    project_id = creds_data['project_id']
    
    print(f"\n📧 Service Account Email: {service_account_email}")
    print(f"🆔 Project ID: {project_id}")
    
    # Update .env file
    env_file = config_dir / ".env"
    
    print(f"\n📝 Updating {env_file}...")
    
    # Read current .env content
    env_lines = []
    if env_file.exists():
        with open(env_file, 'r') as f:
            env_lines = f.readlines()
    
    # Update or add Google Drive settings
    google_drive_vars = {
        'GOOGLE_DRIVE_CREDENTIALS_FILE': 'config/google_drive_credentials.json',
        'GOOGLE_DRIVE_FOLDER_ID': '',  # Will be set later
        'GOOGLE_DRIVE_SERVICE_ACCOUNT_EMAIL': service_account_email
    }
    
    # Process each variable
    for var_name, var_value in google_drive_vars.items():
        # Check if variable already exists
        found = False
        for i, line in enumerate(env_lines):
            if line.strip().startswith(f"{var_name}="):
                env_lines[i] = f"{var_name}={var_value}\n"
                found = True
                break
        
        if not found:
            env_lines.append(f"{var_name}={var_value}\n")
    
    # Write updated .env file
    with open(env_file, 'w') as f:
        f.writelines(env_lines)
    
    print("✅ Updated .env file with Google Drive settings")
    
    # Create a test folder sharing instruction
    print("\n" + "="*50)
    print("🔗 IMPORTANT: Share your Google Drive folder")
    print("="*50)
    print("To allow the service account to access your Google Drive:")
    print(f"1. Go to your Google Drive")
    print(f"2. Create or select the folder where recordings should be stored")
    print(f"3. Right-click → Share")
    print(f"4. Add this email as an Editor:")
    print(f"   📧 {service_account_email}")
    print(f"5. Copy the folder ID from the URL (the part after '/folders/')")
    print(f"6. Update GOOGLE_DRIVE_FOLDER_ID in your .env file")
    print("\nExample folder URL:")
    print("https://drive.google.com/drive/folders/1ABC123DEF456GHI789")
    print("Folder ID would be: 1ABC123DEF456GHI789")
    
    return True

if __name__ == "__main__":
    try:
        setup_google_drive_credentials()
        print("\n🎉 Google Drive API setup completed!")
        print("📝 Next steps:")
        print("   1. Share your Google Drive folder with the service account")
        print("   2. Update GOOGLE_DRIVE_FOLDER_ID in .env")
        print("   3. Run the API test to verify connectivity")
    except KeyboardInterrupt:
        print("\n❌ Setup cancelled by user")
    except Exception as e:
        print(f"\n❌ Setup failed: {e}")