#!/usr/bin/env python3
"""
Update Google Drive upload size limits
"""

import os
from pathlib import Path

def update_env_file():
    env_file = Path('config/.env')
    
    # Read current content
    content = env_file.read_text()
    lines = content.split('\n')
    
    # Add or update size limit settings
    new_lines = []
    size_limit_added = False
    
    for line in lines:
        if line.startswith('# Google Drive folder ID'):
            # Add size limit before the folder ID section
            if not size_limit_added:
                new_lines.append('# Maximum file size for upload (in bytes) - 7GB')
                new_lines.append('MAX_FILE_SIZE_BYTES=7516192768')
                new_lines.append('# Maximum file size for upload (in GB)')
                new_lines.append('MAX_FILE_SIZE_GB=7')
                new_lines.append('')
                size_limit_added = True
        
        new_lines.append(line)
    
    # Write back to file
    env_file.write_text('\n'.join(new_lines))
    print("✅ Updated .env file with 7GB size limits")

if __name__ == "__main__":
    update_env_file()
