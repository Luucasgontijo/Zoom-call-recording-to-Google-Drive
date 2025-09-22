#!/usr/bin/env python3
"""
Simple test script to validate Zoom API configuration and connectivity.
Run this to test your setup safely without any destructive operations.
"""

import os
import sys
import json
from pathlib import Path

# Add the src directory to Python path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

def test_environment_setup():
    """Test if environment is properly set up."""
    print("🔍 Testing Environment Setup...")
    
    # Check if .env file exists
    env_file = Path('config/.env')
    if not env_file.exists():
        print("❌ config/.env file not found!")
        print("   Please copy config/.env.example to config/.env and add your credentials")
        return False
    
    print("✅ config/.env file found")
    
    # Check required directories
    required_dirs = ['config', 'src', 'logs', 'temp']
    for dir_name in required_dirs:
        dir_path = Path(dir_name)
        if not dir_path.exists():
            print(f"📁 Creating directory: {dir_name}")
            dir_path.mkdir(exist_ok=True)
        else:
            print(f"✅ Directory exists: {dir_name}")
    
    return True

def test_imports():
    """Test if all required modules can be imported."""
    print("\n🔍 Testing Python Imports...")
    
    try:
        import requests
        print("✅ requests")
    except ImportError as e:
        print(f"❌ requests: {e}")
        return False
    
    try:
        import yaml
        print("✅ PyYAML")
    except ImportError as e:
        print(f"❌ PyYAML: {e}")
        return False
    
    try:
        from dotenv import load_dotenv
        print("✅ python-dotenv")
    except ImportError as e:
        print(f"❌ python-dotenv: {e}")
        return False
    
    try:
        import jwt
        print("✅ PyJWT")
    except ImportError as e:
        print(f"❌ PyJWT: {e}")
        return False
    
    return True

def load_configuration():
    """Load and validate configuration."""
    print("\n🔍 Testing Configuration Loading...")
    
    try:
        from dotenv import load_dotenv
        load_dotenv('config/.env')
        
        # Check required environment variables
        required_vars = [
            'ZOOM_ACCOUNT_ID',
            'ZOOM_CLIENT_ID', 
            'ZOOM_CLIENT_SECRET'
        ]
        
        missing_vars = []
        for var in required_vars:
            value = os.getenv(var)
            if not value or value.endswith('_here'):
                missing_vars.append(var)
            else:
                print(f"✅ {var}: {value[:8]}...")
        
        if missing_vars:
            print(f"❌ Missing or placeholder values for: {', '.join(missing_vars)}")
            print("   Please update config/.env with your actual Zoom API credentials")
            return None
        
        config = {
            'zoom_account_id': os.getenv('ZOOM_ACCOUNT_ID'),
            'zoom_client_id': os.getenv('ZOOM_CLIENT_ID'),
            'zoom_client_secret': os.getenv('ZOOM_CLIENT_SECRET')
        }
        
        print("✅ Configuration loaded successfully")
        return config
        
    except Exception as e:
        print(f"❌ Configuration loading failed: {e}")
        return None

def test_zoom_token_generation(config):
    """Test Zoom OAuth token generation."""
    print("\n🔍 Testing Zoom API Token Generation...")
    
    try:
        import requests
        import base64
        
        # For Server-to-Server OAuth, we use a different endpoint
        auth_url = 'https://zoom.us/oauth/token'
        
        # Create authorization header
        credentials = f"{config['zoom_client_id']}:{config['zoom_client_secret']}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        
        headers = {
            'Authorization': f'Basic {encoded_credentials}',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        # Server-to-Server OAuth data
        auth_data = {
            'grant_type': 'account_credentials',
            'account_id': config['zoom_account_id']
        }
        
        print("🔄 Requesting OAuth token from Zoom...")
        print(f"   Using Account ID: {config['zoom_account_id'][:8]}...")
        print(f"   Using Client ID: {config['zoom_client_id'][:8]}...")
        print(f"   Auth URL: {auth_url}")
        
        response = requests.post(auth_url, data=auth_data, headers=headers, timeout=10)
        
        if response.status_code == 200:
            token_data = response.json()
            print("✅ Zoom OAuth token obtained successfully!")
            print(f"   Token type: {token_data.get('token_type', 'unknown')}")
            print(f"   Expires in: {token_data.get('expires_in', 'unknown')} seconds")
            return token_data.get('access_token')
        else:
            print(f"❌ Zoom OAuth failed: {response.status_code}")
            print(f"   Response: {response.text}")
            
            # Detailed error explanations
            if response.status_code == 400:
                error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
                error_reason = error_data.get('reason', 'Unknown')
                error_code = error_data.get('error', 'Unknown')
                
                print(f"\n🔍 Error Details:")
                print(f"   Reason: {error_reason}")
                print(f"   Error Code: {error_code}")
                
                if error_code == 'invalid_client':
                    print("\n🛠️  How to fix 'invalid_client' error:")
                    print("   1. Go to https://marketplace.zoom.us/develop/create")
                    print("   2. Make sure you created a 'Server-to-Server OAuth' app (not 'OAuth' app)")
                    print("   3. Check that your Client ID and Client Secret match exactly")
                    print("   4. Ensure the app is 'Activated' (not just created)")
                    print("   5. Verify your account has permission to create marketplace apps")
                    print("\n📋 App Configuration Checklist:")
                    print("   □ App Type: Server-to-Server OAuth")
                    print("   □ App Status: Activated")
                    print("   □ Scopes: recording:read:admin, user:read:admin")
                    print("   □ Client ID matches your .env file")
                    print("   □ Client Secret matches your .env file")
                    print("   □ Account ID matches your .env file")
                
                elif error_code == 'invalid_request':
                    print("\n🛠️  How to fix 'invalid_request' error:")
                    print("   • Check that your Account ID is correct")
                    print("   • Verify the grant_type is 'account_credentials'")
                    
            elif response.status_code == 401:
                print("\n�️  How to fix 401 Unauthorized:")
                print("   • Double-check your Client ID and Client Secret")
                print("   • Make sure there are no extra spaces in your credentials")
            
            return None
            
    except Exception as e:
        print(f"❌ Zoom token generation failed: {e}")
        return None

def test_zoom_api_call(access_token):
    """Test a simple Zoom API call."""
    print("\n🔍 Testing Zoom API Call...")
    
    try:
        import requests
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        # Test getting users (safe read-only operation)
        print("🔄 Fetching user list from Zoom API...")
        response = requests.get('https://api.zoom.us/v2/users', headers=headers, timeout=10)
        
        if response.status_code == 200:
            users_data = response.json()
            user_count = len(users_data.get('users', []))
            print(f"✅ Zoom API call successful!")
            print(f"   Found {user_count} users in your account")
            
            # Show first few users (without sensitive data)
            if user_count > 0:
                print("   Sample users:")
                for user in users_data.get('users', [])[:3]:
                    print(f"     - {user.get('display_name', 'N/A')} ({user.get('email', 'N/A')})")
            
            return True
        else:
            print(f"❌ Zoom API call failed: {response.status_code}")
            print(f"   Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Zoom API call failed: {e}")
        return False

def main():
    """Main test function."""
    print("🚀 Zoom to Google Drive Migration - Safe API Test")
    print("=" * 60)
    print("This test will ONLY check API connectivity - no files will be")
    print("downloaded, uploaded, or deleted. It's completely safe to run.")
    print("=" * 60)
    
    # Step 1: Environment setup
    if not test_environment_setup():
        print("\n❌ Environment setup failed. Please fix the issues above.")
        return False
    
    # Step 2: Test imports
    if not test_imports():
        print("\n❌ Import test failed. Please install requirements:")
        print("   python3 -m pip install --user -r requirements.txt")
        return False
    
    # Step 3: Load configuration
    config = load_configuration()
    if not config:
        print("\n❌ Configuration test failed. Please check your .env file.")
        return False
    
    # Step 4: Test Zoom token generation
    access_token = test_zoom_token_generation(config)
    if not access_token:
        print("\n❌ Zoom authentication failed. Please check your API credentials.")
        return False
    
    # Step 5: Test Zoom API call
    if not test_zoom_api_call(access_token):
        print("\n❌ Zoom API test failed. Please check your API scopes.")
        return False
    
    # Success!
    print("\n" + "=" * 60)
    print("🎉 ALL TESTS PASSED!")
    print("=" * 60)
    print("✅ Your Zoom API configuration is working correctly!")
    print("✅ You can now proceed with dry-run migration testing")
    print("")
    print("Next steps:")
    print("1. Set up Google Drive API credentials (if needed)")
    print("2. Install and configure rclone for Google Drive")
    print("3. Run: python3 test_api.py --dry-run")
    print("=" * 60)
    
    return True

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)