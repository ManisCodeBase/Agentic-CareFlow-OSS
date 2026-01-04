"""
Test to verify email sending is working after SSL fix
"""
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

def test_email_config():
    """Test email configuration"""
    print("="*80)
    print("EMAIL CONFIGURATION TEST")
    print("="*80)
    
    api_key = os.getenv("SENDGRID_API_KEY")
    from_email = os.getenv("SENDGRID_FROM_EMAIL")
    ssl_bypass = os.getenv("SENDGRID_DISABLE_SSL_VERIFY")
    
    print(f"\n✓ SENDGRID_API_KEY: {'✅ Set' if api_key else '❌ Missing'}")
    print(f"✓ SENDGRID_FROM_EMAIL: {from_email or '❌ Missing'}")
    print(f"✓ SENDGRID_DISABLE_SSL_VERIFY: {ssl_bypass}")
    
    if ssl_bypass and ssl_bypass.lower() in ("1", "true", "yes"):
        print("\n⚠️  SSL Verification is DISABLED (using requests library bypass)")
        print("   This is correct for corporate proxy environments")
    else:
        print("\n✓ SSL Verification is ENABLED (using SendGrid SDK)")
    
    print("\n" + "="*80)
    
    return bool(api_key and from_email)


def test_email_sending():
    """Test actual email sending"""
    print("\nTESTING EMAIL SEND...")
    print("="*80)
    
    from services.integrations import send_email
    
    test_email = os.getenv("SENDGRID_FROM_EMAIL")  # Send to self for testing
    
    if not test_email:
        print("❌ Cannot test: SENDGRID_FROM_EMAIL not configured")
        return False
    
    print(f"\nSending test email to: {test_email}")
    
    result = send_email(
        to_email=test_email,
        subject="CareFlow Email Test - SSL Fix Verification",
        content="""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: #667eea;">✅ Email System Working!</h2>
            <p>This is a test email to verify that the SSL certificate fix is working correctly.</p>
            <hr>
            <p><strong>Fix Applied:</strong> SSL verification bypass for corporate proxy environments</p>
            <p><strong>Method:</strong> Using requests library instead of SendGrid SDK</p>
            <p><strong>Timestamp:</strong> January 4, 2026</p>
            <hr>
            <p style="color: #666; font-size: 12px;">
                This email was sent from the CareFlow Agentic Orchestrator backend.
            </p>
        </body>
        </html>
        """
    )
    
    if result:
        print("\n✅ SUCCESS: Email sent successfully!")
        print("   Check your inbox at:", test_email)
    else:
        print("\n❌ FAILED: Email sending failed")
        print("   Check logs above for error details")
    
    print("="*80)
    return result


if __name__ == "__main__":
    print("\n🔧 CareFlow Email System Diagnostic\n")
    
    # Test 1: Configuration
    config_ok = test_email_config()
    
    if not config_ok:
        print("\n❌ Configuration incomplete. Please check .env file.")
        sys.exit(1)
    
    # Test 2: Actual sending
    print("\n")
    send_ok = test_email_sending()
    
    if send_ok:
        print("\n" + "="*80)
        print("✅ ALL TESTS PASSED - Email system is working!")
        print("="*80)
        sys.exit(0)
    else:
        print("\n" + "="*80)
        print("❌ EMAIL SENDING FAILED - Check error logs above")
        print("="*80)
        sys.exit(1)
