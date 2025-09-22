#!/usr/bin/env python3
"""
Test Slack Integration
"""

import os
import requests
from datetime import datetime
from dotenv import load_dotenv

def test_slack_webhook():
    """Test Slack webhook URL"""
    webhook_url = os.getenv('SLACK_WEBHOOK_URL')
    
    if not webhook_url:
        print("❌ No SLACK_WEBHOOK_URL found in .env")
        return False
    
    print("🔗 Testing Slack webhook...")
    
    message = {
        "text": "🧪 Zoom Migration Test",
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*🧪 Slack Test Message*\n\nTime: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\nStatus: Testing Slack integration for Zoom migration system"
                }
            }
        ]
    }
    
    try:
        response = requests.post(webhook_url, json=message)
        if response.status_code == 200:
            print("✅ Slack webhook test successful!")
            return True
        else:
            print(f"❌ Slack webhook failed: {response.status_code} - {response.text}")
            return False
    except Exception as e:
        print(f"❌ Slack webhook error: {e}")
        return False

def test_slack_bot_token():
    """Test Slack bot token"""
    bot_token = os.getenv('SLACK_BOT_TOKEN')
    
    if not bot_token:
        print("❌ No SLACK_BOT_TOKEN found in .env")
        return False
    
    print("🤖 Testing Slack bot token...")
    
    headers = {
        'Authorization': f'Bearer {bot_token}',
        'Content-Type': 'application/json'
    }
    
    # Test auth
    try:
        response = requests.post(
            'https://slack.com/api/auth.test',
            headers=headers
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get('ok'):
                print(f"✅ Bot token valid! Team: {data.get('team')}, User: {data.get('user')}")
                
                # Try to send a test message
                test_message = {
                    'channel': '#tech-slack-app',  # Your preferred channel
                    'text': f'🧪 Zoom Migration Bot Test - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
                    'blocks': [
                        {
                            "type": "section",
                            "text": {
                                "type": "mrkdwn",
                                "text": "*🧪 Zoom Migration Bot Test*\n\n✅ Bot authentication successful!\n📅 Time: " + datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                            }
                        }
                    ]
                }
                
                msg_response = requests.post(
                    'https://slack.com/api/chat.postMessage',
                    headers=headers,
                    json=test_message
                )
                
                if msg_response.status_code == 200:
                    msg_data = msg_response.json()
                    if msg_data.get('ok'):
                        print("✅ Test message sent successfully!")
                        return True
                    else:
                        print(f"❌ Failed to send message: {msg_data.get('error')}")
                        return False
                else:
                    print(f"❌ Message request failed: {msg_response.status_code}")
                    return False
            else:
                print(f"❌ Bot token invalid: {data.get('error')}")
                return False
        else:
            print(f"❌ Auth test failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Bot token test error: {e}")
        return False

def main():
    print("🧪 SLACK INTEGRATION TEST")
    print("=" * 30)
    
    # Load environment variables
    load_dotenv('.env')
    
    webhook_success = test_slack_webhook()
    print()
    bot_success = test_slack_bot_token()
    
    print("\n" + "=" * 30)
    print("📊 TEST RESULTS:")
    print(f"   Webhook: {'✅' if webhook_success else '❌'}")
    print(f"   Bot Token: {'✅' if bot_success else '❌'}")
    
    if webhook_success or bot_success:
        print("\n🎉 Slack integration is working!")
    else:
        print("\n⚠️  Please check your Slack credentials")

if __name__ == "__main__":
    main()