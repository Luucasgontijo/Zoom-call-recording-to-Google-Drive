#!/bin/bash

# VPS Access Setup Script
# This script helps you set up secure SSH access to your VPS

echo "🚀 VPS Access Setup for Zoom Migration System"
echo "============================================="
echo ""

# VPS Information
VPS_HOST="5.161.192.255"
VPS_USER="newdev"
VPS_TEMP_PASSWORD="h5!4G17PfYmM7FfHUw3y"

echo "📋 VPS Information:"
echo "   Host: $VPS_HOST"
echo "   User: $VPS_USER"
echo "   Temp Password: $VPS_TEMP_PASSWORD"
echo ""

# Check if SSH key exists
SSH_KEY_PATH="$HOME/.ssh/id_ed25519"
SSH_PUB_KEY_PATH="$HOME/.ssh/id_ed25519.pub"

echo "🔑 Step 1: Checking SSH Key..."
if [ ! -f "$SSH_KEY_PATH" ]; then
    echo "   SSH key not found. Generating new SSH key..."
    echo "   Please enter your email address for the SSH key:"
    read -p "   Email: " email
    
    ssh-keygen -t ed25519 -C "$email" -f "$SSH_KEY_PATH"
    echo "   ✅ SSH key generated successfully!"
else
    echo "   ✅ SSH key already exists: $SSH_KEY_PATH"
fi

echo ""
echo "🔐 Step 2: Your SSH Public Key"
echo "================================"
echo "Copy this public key (the entire line):"
echo ""
cat "$SSH_PUB_KEY_PATH"
echo ""
echo "================================"
echo ""

echo "📝 Step 3: Manual VPS Setup Instructions"
echo "========================================="
echo ""
echo "1. First login with temporary password:"
echo "   ssh $VPS_USER@$VPS_HOST"
echo "   (Use password: $VPS_TEMP_PASSWORD)"
echo ""
echo "2. Change your password when prompted"
echo ""
echo "3. Set up your SSH key on the VPS:"
echo "   mkdir -p ~/.ssh && chmod 700 ~/.ssh"
echo "   echo 'PASTE_YOUR_PUBLIC_KEY_HERE' >> ~/.ssh/authorized_keys"
echo "   chmod 600 ~/.ssh/authorized_keys"
echo ""
echo "4. Test SSH key login (exit and try again):"
echo "   ssh $VPS_USER@$VPS_HOST"
echo ""
echo "5. Verify access:"
echo "   whoami && id && groups"
echo "   docker ps"
echo ""

# Test connectivity
echo "🧪 Step 4: Test Connection"
echo "=========================="
echo "Would you like to test the SSH connection now? (y/n)"
read -p "Test connection: " test_conn

if [ "$test_conn" = "y" ] || [ "$test_conn" = "Y" ]; then
    echo "Testing SSH connection to $VPS_HOST..."
    ssh -o ConnectTimeout=10 "$VPS_USER@$VPS_HOST" "whoami && echo 'Connection successful!'"
    
    if [ $? -eq 0 ]; then
        echo "✅ SSH connection successful!"
        echo ""
        echo "🚀 Ready for deployment!"
        echo "Run: ./deploy_to_vps.sh to deploy the Zoom migration system"
    else
        echo "❌ SSH connection failed. Please complete the manual setup steps above."
    fi
else
    echo "⚠️  Please complete the SSH setup manually, then run:"
    echo "   ./deploy_to_vps.sh"
fi

echo ""
echo "📚 Next Steps:"
echo "1. Complete SSH setup if not done"
echo "2. Run: ./deploy_to_vps.sh"
echo "3. Configure production environment"
echo "4. Test the migration system"
echo ""