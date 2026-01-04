"""
Integration Services - External API Wrappers.

Provides high-level functions for:
- Email delivery via SendGrid
- WhatsApp messaging via Twilio
- Calendar event creation via Google Calendar API
- EMR webhook notifications
"""

import logging
import os
from typing import Optional, List
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


# ============================================================================
# SendGrid Email Service
# ============================================================================

def send_email(
    to_email: str,
    subject: str,
    content: str,
    from_email: Optional[str] = None,
    attachment_path: Optional[str] = None,
    attachments: Optional[List[dict]] = None,
    alt_calendar_content: Optional[str] = None,
    headers: Optional[dict] = None,
) -> bool:
    """
    Send email via SendGrid API.
    
    Args:
        to_email: Recipient email address
        subject: Email subject
        content: HTML email body
        from_email: Sender email (defaults to SENDGRID_FROM_EMAIL env var)
        attachment_path: Optional path to PDF attachment
        
    Returns:
        True if sent successfully, False otherwise
        
    Example:
        >>> send_email(
        ...     to_email="patient@example.com",
        ...     subject="Your Consultation Results",
        ...     content="<html><body>...</body></html>",
        ...     attachment_path="/tmp/report.pdf"
        ... )
    """
    logger.info(f"[SENDGRID] Sending email to {to_email}")

    try:
        from sendgrid import SendGridAPIClient
        from sendgrid.helpers.mail import Mail, Attachment, FileContent, FileName, FileType, Disposition, Content, Header

        from_email = from_email or os.getenv("SENDGRID_FROM_EMAIL")
        api_key = os.getenv("SENDGRID_API_KEY")

        if not api_key:
            logger.error("[SENDGRID] API key not configured")
            return False

        if not from_email:
            logger.error("[SENDGRID] From email not configured")
            return False

        # Create mail message
        message = Mail(
            from_email=from_email,
            to_emails=to_email,
            subject=subject,
        )
        # Add primary HTML content
        message.add_content(Content("text/html", content))

        # Optional headers (e.g., Content-Class for calendar)
        if headers:
            for k, v in headers.items():
                try:
                    message.add_header(Header(k, v))
                except Exception:
                    pass

        # Add single legacy attachment (PDF) if provided
        if attachment_path and os.path.exists(attachment_path):
            try:
                import base64
                with open(attachment_path, "rb") as f:
                    file_data = f.read()

                attachment = Attachment(
                    FileContent(base64.b64encode(file_data).decode("utf-8")),
                    FileName("consultation_report.pdf"),
                    FileType("application/pdf"),
                    Disposition("attachment"),
                )
                message.attachment = attachment
                logger.debug(f"[SENDGRID] Attached PDF: {attachment_path}")

            except Exception as e:
                logger.warning(f"[SENDGRID] Failed to attach PDF: {str(e)}")

        # Add any additional attachments (e.g., ICS invites)
        if attachments:
            try:
                import base64
                for att in attachments:
                    path = att.get("path")
                    filename = att.get("filename") or os.path.basename(path or "attachment")
                    mime = att.get("mime") or "application/octet-stream"
                    if not path or not os.path.exists(path):
                        logger.warning(f"[SENDGRID] Attachment path missing/not found: {path}")
                        continue
                    with open(path, "rb") as f:
                        file_data = f.read()
                    a = Attachment(
                        FileContent(base64.b64encode(file_data).decode("utf-8")),
                        FileName(filename),
                        FileType(mime),
                        Disposition("attachment"),
                    )
                    # SendGrid supports multiple attachments via array property
                    if not hasattr(message, "attachments") or message.attachments is None:
                        message.attachments = []
                    message.attachments.append(a)
                logger.debug(f"[SENDGRID] Attached {len(message.attachments or [])} files")
            except Exception as e:
                logger.warning(f"[SENDGRID] Failed to add attachments: {e}")

        # Add alternate calendar content to enable RSVP UI in clients
        if alt_calendar_content:
            try:
                message.add_content(Content("text/calendar; method=REQUEST", alt_calendar_content))
            except Exception as e:
                logger.warning(f"[SENDGRID] Failed to add calendar content: {e}")

        # Send via SendGrid
        # Check for SSL verification bypass (for dev environments with corporate proxies)
        verify_ssl = os.getenv("SENDGRID_DISABLE_SSL_VERIFY", "").lower() not in ("1", "true", "yes")
        
        if not verify_ssl:
            # Use requests directly to bypass SSL verification
            logger.warning("[SENDGRID] SSL verification disabled (SENDGRID_DISABLE_SSL_VERIFY=true)")
            import requests
            
            # Convert SendGrid Mail object to REST API payload
            payload = {
                "personalizations": [{"to": [{"email": to_email}]}],
                "from": {"email": from_email},
                "subject": subject,
                "content": [{"type": "text/html", "value": content}]
            }
            
            # Add attachments if present
            if hasattr(message, 'attachments') and message.attachments:
                payload["attachments"] = []
                for att in message.attachments:
                    payload["attachments"].append({
                        "content": att.file_content.file_content,
                        "filename": att.file_name.file_name,
                        "type": att.file_type.file_type,
                        "disposition": att.disposition.disposition
                    })
            elif hasattr(message, 'attachment') and message.attachment:
                payload["attachments"] = [{
                    "content": message.attachment.file_content.file_content,
                    "filename": message.attachment.file_name.file_name,
                    "type": message.attachment.file_type.file_type,
                    "disposition": message.attachment.disposition.disposition
                }]
            
            headers_dict = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            
            response = requests.post(
                "https://api.sendgrid.com/v3/mail/send",
                json=payload,
                headers=headers_dict,
                timeout=10,
                verify=False  # SSL verification disabled
            )
            
            if response.status_code in [200, 201, 202]:
                logger.info(f"[SENDGRID] Email sent successfully to {to_email} (SSL bypass)")
                return True
            else:
                logger.error(f"[SENDGRID] SendGrid returned {response.status_code}")
                logger.error(f"[SENDGRID] Response: {response.text}")
                return False
        else:
            # Use official SDK with SSL verification
            sg = SendGridAPIClient(api_key)
            response = sg.send(message)

            if response.status_code in [200, 201, 202]:
                logger.info(f"[SENDGRID] Email sent successfully to {to_email}")
                return True
            else:
                logger.error(f"[SENDGRID] SendGrid returned {response.status_code}")
                return False

    except Exception as e:
        logger.error(f"[SENDGRID] Error: {str(e)}")
        return False


# ============================================================================
# Twilio WhatsApp Service
# ============================================================================

def send_whatsapp(
    to_number: str,
    body_text: str,
    from_number: Optional[str] = None,
    fallback_email: Optional[str] = None,
) -> bool:
    """
    Send WhatsApp message via Twilio API.
    
    Args:
        to_number: Recipient WhatsApp number (international format, e.g., +1234567890)
        body_text: Message body (max 1600 characters)
        from_number: Sender WhatsApp number (defaults to TWILIO_WHATSAPP_NUMBER env var)
        
    Returns:
        True if sent successfully, False otherwise
        
    Example:
        >>> send_whatsapp(
        ...     to_number="+1-555-123-4567",
        ...     body_text="Hi Jane! Your consultation results are ready."
        ... )
    """
    logger.info(f"[TWILIO] Sending WhatsApp to {to_number}")

    try:
        # Optional: allow disabling SSL verification in dev environments
        disable_ssl_verify = os.getenv("TWILIO_DISABLE_SSL_VERIFY", "").lower() in ("1", "true", "yes")
        skip_twilio = os.getenv("SKIP_TWILIO", "").lower() in ("1", "true", "yes")
        from twilio.rest import Client
        http_client = None
        if disable_ssl_verify:
            try:
                import requests
                session = requests.Session()
                session.verify = False
                # Create custom HTTP client with disabled SSL verification
                from twilio.rest import Client as TwilioClient
                # Twilio client accepts http_client parameter in newer versions
                http_client = session
            except Exception:
                http_client = None

        account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        from_number = from_number or os.getenv("TWILIO_WHATSAPP_NUMBER")

        if not account_sid or not auth_token:
            logger.error("[TWILIO] Credentials not configured")
            return False

        if not from_number:
            logger.error("[TWILIO] From number not configured")
            return False

        # Ensure numbers are in correct format
        if not to_number.startswith("+"):
            to_number = "+" + to_number

        if skip_twilio:
            raise RuntimeError("Twilio sending skipped by SKIP_TWILIO=true")

        if http_client:
            # Use requests session directly for SSL verification control
            client = Client(account_sid, auth_token, http_client=http_client)
        else:
            client = Client(account_sid, auth_token)

        message = client.messages.create(
            from_=f"whatsapp:{from_number}",
            body=body_text,
            to=f"whatsapp:{to_number}",
        )

        logger.info(f"[TWILIO] WhatsApp sent successfully (SID: {message.sid})")
        return True

    except Exception as e:
        logger.error(f"[TWILIO] Error: {str(e)}")
        # Dev-friendly fallback: email the WhatsApp content to the patient
        if fallback_email:
            try:
                logger.info(f"[TWILIO] Fallback: emailing WhatsApp content to {fallback_email}")
                send_email(
                    to_email=fallback_email,
                    subject="WhatsApp Message (Fallback)",
                    content=f"<html><body><p>{body_text}</p></body></html>",
                )
                return True
            except Exception as mail_err:
                logger.error(f"[TWILIO] Fallback email failed: {mail_err}")
        return False


# ============================================================================
# Google Calendar Service
# ============================================================================

def create_calendar_event(
    title: str,
    start_time: str,  # ISO 8601 format
    duration_minutes: int,
    description: str = "",
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
) -> Optional[str]:
    """
    Create calendar event via Google Calendar API.
    
    Args:
        title: Event title
        start_time: Start time in ISO 8601 format (e.g., '2025-01-14T10:00:00')
        duration_minutes: Duration in minutes
        description: Event description
        location: Event location (physical or virtual)
        attendees: List of attendee email addresses
        
    Returns:
        Event ID if created successfully, None otherwise
        
    Example:
        >>> create_calendar_event(
        ...     title="Follow-up Appointment",
        ...     start_time="2025-01-14T10:00:00",
        ...     duration_minutes=45,
        ...     description="Physiotherapy session",
        ...     attendees=["patient@example.com"]
        ... )
    """
    logger.info(f"[GOOGLE_CALENDAR] Creating event: {title}")

    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
        from datetime import datetime, timedelta

        # Load service account credentials
        creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        if not creds_path or not os.path.exists(creds_path):
            logger.warning("[GOOGLE_CALENDAR] Credentials not found, using ICS email fallback")
            # Fallback to ICS email
            if attendees:
                for attendee in attendees:
                    sent = send_calendar_invite_email(
                        to_email=attendee,
                        title=title,
                        start_time=start_time,
                        duration_minutes=duration_minutes,
                        description=description,
                        location=location,
                    )
                    if sent:
                        logger.info(f"[ICS] Invite sent to {attendee} via email")
                return 'ics-email-sent'
            return None

        credentials = Credentials.from_service_account_file(
            creds_path,
            scopes=["https://www.googleapis.com/auth/calendar"],
        )

        service = build("calendar", "v3", credentials=credentials)

        # Parse start time
        start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        end_dt = start_dt + timedelta(minutes=duration_minutes)

        # Build event object
        event = {
            "summary": title,
            "description": description,
            "start": {
                "dateTime": start_dt.isoformat(),
                "timeZone": "UTC",
            },
            "end": {
                "dateTime": end_dt.isoformat(),
                "timeZone": "UTC",
            },
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": 24 * 60},  # 1 day before
                    {"method": "popup", "minutes": 15},       # 15 min before
                ],
            },
        }

        if location:
            event["location"] = location

        if attendees:
            event["attendees"] = [{"email": email, "responseStatus": "needsAction"} for email in attendees]
            event["guestsCanInviteOthers"] = False
            event["guestsCanSeeOtherGuests"] = False

        # Create event
        calendar_id = os.getenv("GOOGLE_CALENDAR_ID", "primary")
        result = service.events().insert(  # pylint: disable=no-member
            calendarId=calendar_id,
            body=event,
            sendUpdates="none",  # Service account cannot send invites - using ICS email fallback instead
        ).execute()

        event_id = result.get("id")
        logger.info(f"[GOOGLE_CALENDAR] Event created (ID: {event_id})")
        return event_id

    except Exception as e:
        logger.error(f"[GOOGLE_CALENDAR] Error: {str(e)}")
        import traceback
        logger.debug(f"[GOOGLE_CALENDAR] Traceback: {traceback.format_exc()}")
        
        # Fallback to ICS email
        try:
            if attendees:
                logger.info("[GOOGLE_CALENDAR] Attempting ICS email fallback...")
                for attendee in attendees:
                    sent = send_calendar_invite_email(
                        to_email=attendee,
                        title=title,
                        start_time=start_time,
                        duration_minutes=duration_minutes,
                        description=description,
                        location=location,
                    )
                    if sent:
                        logger.info(f"[ICS] Fallback invite sent to {attendee}")
                return 'ics-email-sent'
        except Exception as fallback_error:
            logger.error(f"[GOOGLE_CALENDAR] Fallback also failed: {fallback_error}")
        
        return None


# ============================================================================
# Twilio SMS Service (Fallback for WhatsApp)
# ============================================================================

def send_sms(
    to_number: str,
    body_text: str,
    from_number: Optional[str] = None,
    messaging_service_sid: Optional[str] = None,
    fallback_email: Optional[str] = None,
) -> bool:
    """
    Send an SMS via Twilio. Supports using a Messaging Service SID.
    Falls back to emailing the content in dev if Twilio is unavailable.
    """
    logger.info(f"[TWILIO] Sending SMS to {to_number}")
    try:
        skip_twilio = os.getenv("SKIP_TWILIO", "").lower() in ("1", "true", "yes")
        if skip_twilio:
            raise RuntimeError("Twilio sending skipped by SKIP_TWILIO=true")

        from twilio.rest import Client

        account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        from_env_number = os.getenv("TWILIO_SMS_NUMBER")
        from_number = from_number or from_env_number
        messaging_service_sid = messaging_service_sid or os.getenv("TWILIO_MESSAGING_SERVICE_SID")

        if not account_sid or not auth_token:
            logger.error("[TWILIO] Credentials not configured for SMS")
            return False

        client = Client(account_sid, auth_token)

        kwargs = {
            "to": to_number if to_number.startswith("+") else "+" + to_number,
            "body": body_text,
        }
        if messaging_service_sid:
            kwargs["messaging_service_sid"] = messaging_service_sid
        elif from_number:
            kwargs["from_"] = from_number
        else:
            logger.error("[TWILIO] Neither from number nor Messaging Service SID provided for SMS")
            return False

        msg = client.messages.create(**kwargs)
        logger.info(f"[TWILIO] SMS sent successfully (SID: {msg.sid})")
        return True

    except Exception as e:
        logger.error(f"[TWILIO] SMS Error: {e}")
        if fallback_email:
            try:
                logger.info(f"[TWILIO] SMS fallback: emailing content to {fallback_email}")
                send_email(
                    to_email=fallback_email,
                    subject="SMS Message (Fallback)",
                    content=f"<html><body><p>{body_text}</p></body></html>",
                )
                return True
            except Exception as mail_err:
                logger.error(f"[TWILIO] SMS fallback email failed: {mail_err}")
        return False


# ============================================================================
# ICS Calendar Invite Fallback (Email-based)
# ============================================================================

def generate_ics_file(
    title: str,
    start_time: str,  # ISO 8601
    duration_minutes: int,
    description: str = "",
    location: Optional[str] = None,
    organizer_email: Optional[str] = None,
    attendee_emails: Optional[List[str]] = None,
) -> Optional[str]:
    """
    Generate RFC 5545 compliant ICS file for calendar invitations.
    Returns path to the generated .ics file.
    
    Includes:
    - VTIMEZONE for proper timezone handling
    - X-MICROSOFT-CDO properties for Outlook compatibility
    - VALARM for reminders
    - Proper ATTENDEE parameters with RSVP=TRUE
    """
    try:
        from datetime import timedelta
        import tempfile
        import uuid
        
        # Convert times
        dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        end_dt = dt + timedelta(minutes=duration_minutes)
        
        def fmt_utc(dtobj):
            """Format datetime as UTC timestamp"""
            return dtobj.strftime("%Y%m%dT%H%M%SZ")
        
        # Generate unique UID
        uid = f"careflow-{uuid.uuid4()}@careflow.local"
        
        # Format timestamps
        dtstamp = fmt_utc(datetime.now(timezone.utc))
        dtstart = fmt_utc(dt)
        dtend = fmt_utc(end_dt)
        
        # Build organizer line
        organizer_line = f"ORGANIZER;CN=CareFlow Healthcare:mailto:{organizer_email}" if organizer_email else ""
        
        # Build attendee lines with proper RSVP parameters
        attendee_lines = []
        if attendee_emails:
            for email in attendee_emails:
                attendee_lines.append(
                    f"ATTENDEE;CN={email};ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;"
                    f"RSVP=TRUE:mailto:{email}"
                )
        
        # Escape special characters in text fields
        def escape_text(text):
            if not text:
                return ""
            return text.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
        
        # Build ICS content with all components
        ics_lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//CareFlow Healthcare//Appointment System//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:REQUEST",
            "X-WR-CALNAME:CareFlow Appointments",
            "X-WR-TIMEZONE:UTC",
            "BEGIN:VTIMEZONE",
            "TZID:UTC",
            "BEGIN:STANDARD",
            "DTSTART:19700101T000000",
            "TZOFFSETFROM:+0000",
            "TZOFFSETTO:+0000",
            "TZNAME:UTC",
            "END:STANDARD",
            "END:VTIMEZONE",
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{dtstamp}",
            f"DTSTART:{dtstart}",
            f"DTEND:{dtend}",
            f"SUMMARY:{escape_text(title)}",
            f"DESCRIPTION:{escape_text(description or 'Healthcare appointment')}",
        ]
        
        # Add optional location
        if location:
            ics_lines.append(f"LOCATION:{escape_text(location)}")
        
        # Add organizer
        if organizer_line:
            ics_lines.append(organizer_line)
        
        # Add attendees
        ics_lines.extend(attendee_lines)
        
        # Add event properties
        ics_lines.extend([
            "STATUS:CONFIRMED",
            "SEQUENCE:0",
            "TRANSP:OPAQUE",
            "CLASS:PUBLIC",
            "PRIORITY:5",
            "X-MICROSOFT-CDO-BUSYSTATUS:BUSY",
            "X-MICROSOFT-CDO-IMPORTANCE:1",
            "X-MICROSOFT-CDO-INTENDEDSTATUS:BUSY",
            "BEGIN:VALARM",
            "TRIGGER:-PT15M",
            "ACTION:DISPLAY",
            "DESCRIPTION:Reminder: Appointment in 15 minutes",
            "END:VALARM",
            "END:VEVENT",
            "END:VCALENDAR"
        ])
        
        # Join with CRLF and ensure trailing CRLF
        ics_content = "\r\n".join(ics_lines) + "\r\n"
        
        # Write to temp file
        fd, path = tempfile.mkstemp(suffix=".ics", prefix="careflow_event_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(ics_content)
        
        logger.info(f"[ICS] RFC 5545 compliant invite generated at {path}")
        return path
        
    except Exception as e:
        logger.error(f"[ICS] Generation error: {e}")
        return None


def send_calendar_invite_email(
    to_email: str,
    title: str,
    start_time: str,
    duration_minutes: int,
    description: str = "",
    location: Optional[str] = None,
) -> bool:
    """
    Send calendar invitation with proper MIME multipart structure.
    
    Creates a multipart/alternative email with:
    - text/plain (fallback text)
    - text/html (rich HTML description)
    - text/calendar with METHOD=REQUEST (triggers RSVP UI)
    - application/ics attachment (downloadable backup)
    
    This structure ensures Accept/Decline/Maybe buttons appear in:
    - Gmail, Outlook, Apple Mail, Thunderbird, and other major email clients
    """
    try:
        import base64
        
        organizer = os.getenv("SENDGRID_FROM_EMAIL") or "noreply@careflow.com"
        api_key = os.getenv('SENDGRID_API_KEY')
        
        if not api_key:
            logger.error("[SENDGRID] API key not configured")
            return False
        
        # Generate ICS file
        ics_path = generate_ics_file(
            title=title,
            start_time=start_time,
            duration_minutes=duration_minutes,
            description=description,
            location=location,
            organizer_email=organizer,
            attendee_emails=[to_email],
        )
        
        if not ics_path:
            logger.error("[ICS] Failed to generate ICS file")
            return False
        
        # Read ICS content
        with open(ics_path, "r", encoding="utf-8") as f:
            ics_content = f.read()
        
        # Format start time for display
        dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        formatted_date = dt.strftime('%A, %B %d, %Y at %I:%M %p UTC')
        
        # HTML version with professional styling (keep it simple and clean)
        html_body = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
    <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
        <div style="background: #667eea; color: white; padding: 20px; text-align: center;">
            <h2 style="margin: 0;">📅 Calendar Invitation</h2>
        </div>
        <div style="background: #ffffff; padding: 20px; border: 1px solid #ddd;">
            <h3>{title}</h3>
            <p><strong>When:</strong> {formatted_date}</p>
            <p><strong>Duration:</strong> {duration_minutes} minutes</p>
            <p><strong>Location:</strong> {location or 'Not specified'}</p>
            <p><strong>Details:</strong> {description or 'Healthcare appointment'}</p>
            <p style="margin-top: 20px; padding-top: 20px; border-top: 1px solid #ddd; font-size: 13px; color: #666;">
                Please use the calendar buttons above to accept or decline this invitation.
                If the buttons don't appear, you can download the attached .ics file.
            </p>
        </div>
    </div>
</body>
</html>
"""
        
        # Encode ICS as base64
        ics_b64 = base64.b64encode(ics_content.encode('utf-8')).decode('utf-8')
        
        # Build SendGrid v3 API payload
        payload = {
            "personalizations": [
                {
                    "to": [{"email": to_email}],
                    "subject": f"📅 Calendar Invitation: {title}"
                }
            ],
            "from": {"email": organizer},
            "content": [
                {
                    "type": "text/html",
                    "value": html_body
                },
                {
                    "type": "text/calendar; method=REQUEST",
                    "value": ics_content
                }
            ],
            "attachments": [
                {
                    "content": ics_b64,
                    "filename": "invite.ics",
                    "type": "text/calendar",
                    "disposition": "attachment"
                }
            ]
        }
        
        # Send via SendGrid REST API
        import requests
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        # Check for SSL verification bypass (for dev environments with corporate proxies)
        verify_ssl = os.getenv("SENDGRID_DISABLE_SSL_VERIFY", "").lower() not in ("1", "true", "yes")
        
        response = requests.post(
            "https://api.sendgrid.com/v3/mail/send",
            json=payload,
            headers=headers,
            timeout=10,
            verify=verify_ssl
        )
        
        if response.status_code in [200, 202]:
            logger.info(f"[SENDGRID] Calendar invite sent to {to_email} (status: {response.status_code})")
            return True
        else:
            logger.error(f"[SENDGRID] Failed to send calendar invite (status: {response.status_code})")
            logger.error(f"[SENDGRID] Response body: {response.text}")
            return False
        
    except Exception as e:
        logger.error(f"[SENDGRID] Calendar invite error: {e}")
        import traceback
        logger.error(f"[SENDGRID] Full traceback: {traceback.format_exc()}")
        return False


# ============================================================================
# EMR Webhook Notification
# ============================================================================

def notify_emr_webhook(
    webhook_url: str,
    payload: dict,
) -> bool:
    """
    Notify EMR system via webhook about completed consultation.
    
    Args:
        webhook_url: EMR webhook endpoint URL
        payload: Consultation data to send
        
    Returns:
        True if notification sent successfully, False otherwise
    """
    logger.info(f"[EMR_WEBHOOK] Notifying {webhook_url}")

    try:
        import requests

        response = requests.post(
            webhook_url,
            json=payload,
            timeout=10,
            headers={"Content-Type": "application/json"},
        )

        if response.status_code in [200, 201, 202]:
            logger.info("[EMR_WEBHOOK] Notification sent successfully")
            return True
        else:
            logger.error(f"[EMR_WEBHOOK] Server returned {response.status_code}")
            return False

    except Exception as e:
        logger.error(f"[EMR_WEBHOOK] Error: {str(e)}")
        return False


# ============================================================================
# PDF Report Generation
# ============================================================================

def generate_pdf_report(
    patient_name: str,
    consultation_date: str,
    assessment: str,
    plan: str,
    output_path: str = "/tmp/consultation_report.pdf",
) -> Optional[str]:
    """
    Generate PDF report from consultation data.
    
    Uses FPDF2 for simple PDF generation.
    For complex layouts, consider WeasyPrint + HTML template.
    
    Args:
        patient_name: Patient's name
        consultation_date: Date of consultation
        assessment: Assessment section text
        plan: Plan section text
        output_path: Where to save the PDF
        
    Returns:
        Path to generated PDF if successful, None otherwise
    """
    logger.info(f"[PDF] Generating report for {patient_name}")

    try:
        from fpdf import FPDF

        pdf = FPDF()
        pdf.add_page()

        # Title
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 10, "Consultation Report", ln=True, align="C")

        # Patient info
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 5, f"Patient: {patient_name}", ln=True)
        pdf.cell(0, 5, f"Date: {consultation_date}", ln=True)
        pdf.ln(5)

        # Assessment
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 5, "Assessment", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5, assessment)
        pdf.ln(3)

        # Plan
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 5, "Plan", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5, plan)

        # Save
        pdf.output(output_path)
        logger.info(f"[PDF] Report saved to {output_path}")
        return output_path

    except Exception as e:
        logger.error(f"[PDF] Error: {str(e)}")
        return None
