"""Services package - External integrations and utilities."""

# Ensure that rag_service.py exists in the same directory and is correctly named
from .integrations import (
    send_email,
    send_whatsapp,
    create_calendar_event,
    notify_emr_webhook,
    generate_pdf_report,
)

__all__ = [
    "send_email",
    "send_whatsapp",
    "create_calendar_event",
    "notify_emr_webhook",
    "generate_pdf_report",
]
