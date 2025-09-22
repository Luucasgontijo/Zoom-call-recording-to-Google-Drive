#!/usr/bin/env python3
"""
Get service account Client ID for domain-wide delegation
"""

import json

def main():
    with open('config/google_drive_credentials.json', 'r') as f:
        creds = json.load(f)
    
    print("📋 Service Account Information for Admin:")
    print("=" * 50)
    print(f"Service Account Email: {creds['client_email']}")
    print(f"Client ID: {creds['client_id']}")
    print(f"Project ID: {creds['project_id']}")
    print("")
    print("Send this Client ID to your Google Workspace admin!")

if __name__ == "__main__":
    main()
