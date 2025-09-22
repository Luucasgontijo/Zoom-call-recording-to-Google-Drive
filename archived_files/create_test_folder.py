from google.oauth2 import service_account
from googleapiclient.discovery import build
import os
from dotenv import load_dotenv

load_dotenv('config/.env')

credentials = service_account.Credentials.from_service_account_file(
    'config/google_drive_credentials.json',
    scopes=['https://www.googleapis.com/auth/drive']
)
service = build('drive', 'v3', credentials=credentials)

# Create test folder
folder_metadata = {
    'name': 'ZOOM MIGRATION TEST - DELETE AFTER',
    'mimeType': 'application/vnd.google-apps.folder'
}

folder = service.files().create(body=folder_metadata).execute()
folder_id = folder.get('id')

print(f"✅ Test folder created!")
print(f"📁 Folder ID: {folder_id}")
print(f"🔗 Link: https://drive.google.com/drive/folders/{folder_id}")
print(f"\nAdd this to your .env for testing:")
print(f"GOOGLE_DRIVE_FOLDER_ID={folder_id}")
