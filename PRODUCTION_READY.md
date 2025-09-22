# 🚀 VPS Production Deployment - Quick Start Guide

## 📋 What You Have Ready

✅ **Complete Migration System** - All components tested and working  
✅ **API Integrations** - Zoom and Google Drive authenticated  
✅ **Configuration Files** - Environment variables and credentials set up  
✅ **Deployment Scripts** - Automated VPS setup and deployment  
✅ **Production Scripts** - Ready-to-run migration automation  

## 🖥️ VPS Deployment Steps

### 1. Upload Files to VPS
```bash
# Transfer your configuration files
scp config/.env ubuntu@your-vps:/home/ubuntu/
scp config/oauth_credentials.json ubuntu@your-vps:/home/ubuntu/
```

### 2. Run Automated Deployment
```bash
# SSH into your VPS
ssh ubuntu@your-vps

# Download and run deployment script
wget https://raw.githubusercontent.com/Luucasgontijo/Zoom-call-recording-to-Google-Drive/main/deploy_to_vps.sh
chmod +x deploy_to_vps.sh
./deploy_to_vps.sh
```

### 3. Choose Your Deployment Method

**Option A: Manual Run (Test First)**
```bash
cd Zoom-call-recording-to-Google-Drive
python3 src/main.py
```

**Option B: Scheduled Daily (Recommended)**
```bash
# Automatically runs every day at 2 AM
crontab -e
# Add: 0 2 * * * cd /path/to/project && python3 src/main.py >> logs/migration.log 2>&1
```

**Option C: Systemd Service (Always Available)**
```bash
sudo systemctl start zoom-migration
sudo systemctl enable zoom-migration
```

## ⚙️ Production Configuration

### Critical Settings in `.env`:
```bash
# PRODUCTION MODE (IMPORTANT!)
DRY_RUN_MODE=false
DISABLE_FILE_OPERATIONS=false
DISABLE_ZOOM_DELETION=false

# Your API credentials
ZOOM_ACCOUNT_ID=your_account_id
ZOOM_CLIENT_ID=your_client_id
ZOOM_CLIENT_SECRET=your_client_secret
GOOGLE_DRIVE_FOLDER_ID=your_folder_id

# Slack notifications (highly recommended)
SLACK_WEBHOOK_URL=your_webhook_url
```

## 📊 What Will Happen in Production

### Automated Workflow:
1. **🔍 Discovery**: Scans all Zoom users for recordings older than 19 days
2. **📁 Organization**: Creates organized folders in Google Drive
3. **⬇️ Download**: Downloads recordings from Zoom with retry logic
4. **⬆️ Upload**: Uploads to Google Drive with proper naming
5. **✅ Verification**: Confirms successful upload
6. **🗑️ Cleanup**: Deletes from Zoom after 1-hour delay (configurable)
7. **📋 Tracking**: Logs everything to database and files

### File Organization:
```
Google Drive/
└── wb-test/
    ├── user1@company.com/
    │   └── Meeting Topic - 2025-09-18T22:36:04Z - meeting_id/
    │       ├── Meeting Topic - 2025-09-18T22:36:04Z - MP4 - meeting_id.mp4
    │       ├── Meeting Topic - 2025-09-18T22:36:04Z - M4A - meeting_id.m4a
    │       └── Meeting Topic - 2025-09-18T22:36:04Z - TRANSCRIPT - meeting_id.vtt
    └── user2@company.com/
        └── ...
```

## 🔍 Monitoring & Logs

### View Real-time Logs:
```bash
tail -f logs/migration.log
```

### Check System Status:
```bash
# If using systemd
sudo systemctl status zoom-migration

# If using cron
crontab -l
```

### Monitor VPS Resources:
```bash
# Disk space (important!)
df -h

# Memory usage
free -h

# Process status
htop
```

## 🚨 Safety Features

✅ **Dry Run Mode**: Test without making changes  
✅ **Retry Logic**: Handles temporary failures automatically  
✅ **Database Tracking**: Prevents duplicate processing  
✅ **Comprehensive Logging**: Full audit trail  
✅ **Configurable Delays**: Ensures upload completion before deletion  
✅ **Error Handling**: Graceful failure recovery  

## 📱 Monitoring Alerts

Set up Slack notifications to get real-time updates:
- ✅ Migration start/completion
- ❌ Errors and failures  
- 📊 Daily summary reports
- 💾 Storage space warnings

## 🔧 Troubleshooting

### Common Issues:
1. **Authentication Failures**: Check .env credentials
2. **Disk Space**: Monitor /tmp and project directories
3. **Network Issues**: Retry logic handles temporary failures
4. **API Limits**: Built-in rate limiting and delays

### Getting Help:
```bash
# Check logs
tail -100 logs/migration.log

# Test connectivity
python3 test_simple_migration.py

# Verify configuration
python3 -c "from src.config import config; print(config.validate())"
```

## 🎯 Production Checklist

Before going live:
- [ ] Set `DRY_RUN_MODE=false`
- [ ] Configure Slack notifications
- [ ] Test with small batch first
- [ ] Monitor disk space
- [ ] Set up log rotation
- [ ] Schedule regular backups
- [ ] Document your VPS access details

## 🚀 You're Ready!

Your complete Zoom to Google Drive migration system is production-ready. The automated workflow will handle everything from discovery to cleanup, with comprehensive monitoring and error handling.

**Start with a test run, then deploy to production when satisfied!**