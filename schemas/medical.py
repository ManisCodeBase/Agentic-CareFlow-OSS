"""
Pydantic schemas for medical data structures.
Type-safe models for SOAP notes, prescriptions, communications, and scheduling.
"""

from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Optional, Literal, Dict, Any
from datetime import datetime, date, timezone
from enum import Enum


# ============================================================================
# SOAP Note Components
# ============================================================================

class SOAPNote(BaseModel):
    """Structured SOAP note from clinical consultation."""
    subjective: str = Field(
        ..., 
        description="Patient's reported symptoms and medical history",
        min_length=10
    )
    objective: str = Field(
        ..., 
        description="Clinician's observations (vitals, exam findings)",
        min_length=10
    )
    assessment: str = Field(
        ..., 
        description="Clinical diagnosis and problem list",
        min_length=10
    )
    plan: str = Field(
        ..., 
        description="Treatment plan including medications, referrals, follow-up",
        min_length=10
    )

    class Config:
        json_schema_extra = {
            "example": {
                "subjective": "Patient reports persistent left knee pain for 3 weeks",
                "objective": "BP 120/80, HR 78. Left knee exam shows mild swelling.",
                "assessment": "Acute pain in left knee, likely ligament sprain",
                "plan": "NSAIDs, ice therapy, physiotherapy referral. Follow-up in 2 weeks."
            }
        }


# ============================================================================
# ICD-10 Coding & Medical Codes
# ============================================================================

class ICD10Code(BaseModel):
    """Validated ICD-10 code from RAG retrieval."""
    code: str = Field(..., description="ICD-10 diagnosis code (e.g., M25.561)")
    description: str = Field(..., description="Human-readable diagnosis description")
    similarity_score: float = Field(
        ..., 
        ge=0.0, 
        le=1.0,
        description="Semantic similarity score from RAG (0-1)"
    )
    specificity_warning: Optional[str] = Field(
        default=None,
        description="Warning if code is non-specific (e.g., 'Consider specifying laterality')"
    )

    @field_validator('similarity_score')
    @classmethod
    def clamp_similarity_score(cls, v: float) -> float:
        """Clamp similarity scores to [0, 1] to handle floating-point precision issues."""
        return max(0.0, min(1.0, v))

    class Config:
        json_schema_extra = {
            "example": {
                "code": "M25.561",
                "description": "Pain in left knee",
                "similarity_score": 0.92,
                "specificity_warning": None
            }
        }


# ============================================================================
# Prescription & Medication Management
# ============================================================================

class FrequencyEnum(str, Enum):
    """Common prescription frequencies."""
    ONCE_DAILY = "once_daily"
    TWICE_DAILY = "twice_daily"
    THREE_TIMES_DAILY = "three_times_daily"
    FOUR_TIMES_DAILY = "four_times_daily"
    EVERY_6_HOURS = "every_6_hours"
    EVERY_8_HOURS = "every_8_hours"
    EVERY_12_HOURS = "every_12_hours"
    AS_NEEDED = "as_needed"


class PrescriptionItem(BaseModel):
    """Structured prescription for a single medication."""
    drug_name: str = Field(..., description="Generic or brand name of medication")
    dosage: str = Field(..., description="Dose amount (e.g., '500mg', '10 mL')")
    frequency: FrequencyEnum = Field(..., description="Frequency of administration")
    duration: str = Field(..., description="Duration of treatment (e.g., '7 days', '4 weeks')")
    notes: Optional[str] = Field(default=None, description="Special instructions or warnings")
    contraindication_check: Optional[str] = Field(
        default=None,
        description="Any contraindications flagged (pregnancy, allergies, drug interactions)"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "drug_name": "Ibuprofen",
                "dosage": "400mg",
                "frequency": "three_times_daily",
                "duration": "10 days",
                "notes": "Take with food",
                "contraindication_check": None
            }
        }


# ============================================================================
# Scheduling & Calendar Events
# ============================================================================

class CalendarEvent(BaseModel):
    """Calendar event for follow-up appointments or referrals."""
    event_title: str = Field(..., description="Title of the appointment or event")
    start_time: str = Field(
        ..., 
        description="Start time in ISO 8601 format (e.g., '2025-01-14T10:00:00')"
    )
    duration_minutes: int = Field(..., ge=5, le=480, description="Event duration in minutes")
    description: str = Field(..., description="Appointment details and context")
    location: Optional[str] = Field(default=None, description="Physical or virtual meeting location")
    attendees: Optional[List[str]] = Field(default=None, description="Email addresses of attendees")

    @field_validator('start_time')
    @classmethod
    def validate_iso_datetime(cls, v):
        """Ensure start_time is valid ISO 8601 format."""
        try:
            datetime.fromisoformat(v.replace('Z', '+00:00'))
            return v
        except ValueError:
            raise ValueError("start_time must be in ISO 8601 format")

    class Config:
        json_schema_extra = {
            "example": {
                "event_title": "Physiotherapy Follow-up",
                "start_time": "2025-01-14T10:00:00",
                "duration_minutes": 45,
                "description": "Follow-up physical therapy session for knee injury",
                "location": "Physiotherapy Clinic, Room 3",
                "attendees": ["patient@email.com", "therapist@clinic.com"]
            }
        }


# ============================================================================
# Communications (Email, WhatsApp, PDF)
# ============================================================================

class CommunicationDrafts(BaseModel):
    """Drafted communications to send to patient."""
    email_subject: str = Field(..., description="Email subject line")
    email_body: str = Field(..., description="HTML-formatted email body")
    whatsapp_message: str = Field(
        ..., 
        description="WhatsApp message (character-limited summary)",
        max_length=1600
    )
    pdf_file_path: Optional[str] = Field(
        default=None,
        description="Path to generated PDF report (if generated)"
    )
    tone: str = Field(default="professional", description="Tone of communication (professional/friendly)")

    class Config:
        json_schema_extra = {
            "example": {
                "email_subject": "Your Consultation Results - Follow-up Instructions",
                "email_body": "<html><body>Dear Jane,<br/>Your test results are ready...</body></html>",
                "whatsapp_message": "Hi Jane! Your consultation is complete. Please see attached PDF for details.",
                "pdf_file_path": "/tmp/consultation_report_123.pdf",
                "tone": "professional"
            }
        }


# ============================================================================
# Patient Context & Input Payloads
# ============================================================================

class PatientContext(BaseModel):
    """Patient demographic and contact information."""
    patient_id: str = Field(..., description="Unique patient identifier (UUID)")
    full_name: str = Field(..., description="Patient's full name")
    email: Optional[EmailStr] = Field(default=None, description="Patient's email address")
    phone: Optional[str] = Field(default=None, description="Patient's phone number")
    date_of_birth: Optional[date] = Field(default=None, description="Patient's date of birth")
    clinical_notes: Optional[str] = Field(
        default=None, 
        description="Additional clinical notes or corrective guidance from physician"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "550e8400-e29b-41d4-a716-446655440000",
                "full_name": "Jane Doe",
                "email": "jane.doe@example.com",
                "phone": "+1-555-123-4567",
                "date_of_birth": "1990-05-15",
                "clinical_notes": None
            }
        }


class ConsultationInput(BaseModel):
    """Main input payload from Mobile App to Agentic Backend."""
    consultation_id: str = Field(..., description="Unique consultation session ID (UUID)")
    patient_id: str = Field(..., description="Patient identifier")
    doctor_id: str = Field(..., description="Consulting physician identifier")
    soap_note: SOAPNote = Field(..., description="Structured SOAP note from consultation")
    patient_context: Optional[PatientContext] = Field(
        default=None,
        description="Optional patient demographic info (can be fetched from DB if omitted)"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "consultation_id": "550e8400-e29b-41d4-a716-446655440000",
                "patient_id": "123",
                "doctor_id": "doc_456",
                "soap_note": {
                    "subjective": "Patient reports persistent left knee pain for 3 weeks",
                    "objective": "BP 120/80, HR 78. Left knee exam shows mild swelling.",
                    "assessment": "Acute pain in left knee, likely ligament sprain",
                    "plan": "NSAIDs, ice therapy, physiotherapy referral. Follow-up in 2 weeks."
                },
                "patient_context": {
                    "patient_id": "123",
                    "full_name": "Jane Doe",
                    "email": "jane@example.com",
                    "phone": "+1-555-123-4567"
                }
            }
        }


# ============================================================================
# Approval & Resume Payloads - Enhanced for Full Component Editing
# ============================================================================

class PrescriptionEdit(BaseModel):
    """Edit operation for a single prescription."""
    index: int = Field(..., ge=0, description="Index of prescription in rx_plan array")
    drug_name: Optional[str] = Field(default=None, description="New drug name (omit to keep original)")
    dosage: Optional[str] = Field(default=None, description="New dosage (omit to keep original)")
    frequency: Optional[FrequencyEnum] = Field(default=None, description="New frequency (omit to keep original)")
    duration: Optional[str] = Field(default=None, description="New duration (omit to keep original)")
    notes: Optional[str] = Field(default=None, description="New notes (omit to keep original)")
    action: str = Field(default="edit", description="Action: 'edit' or 'remove'")

    class Config:
        json_schema_extra = {
            "example": {
                "index": 0,
                "drug_name": None,
                "dosage": "500mg",
                "frequency": "twice_daily",
                "duration": None,
                "notes": "Take with food",
                "action": "edit"
            }
        }


class CalendarEventEdit(BaseModel):
    """Edit operation for a calendar event."""
    index: int = Field(..., ge=0, description="Index of event in calendar_plan array")
    event_title: Optional[str] = Field(default=None, description="New event title")
    start_time: Optional[str] = Field(default=None, description="New start time (ISO 8601)")
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=480, description="New duration")
    description: Optional[str] = Field(default=None, description="New description")
    location: Optional[str] = Field(default=None, description="New location")
    action: str = Field(default="edit", description="Action: 'edit' or 'remove'")

    class Config:
        json_schema_extra = {
            "example": {
                "index": 0,
                "event_title": "Follow-up Consultation",
                "start_time": "2025-01-20T14:00:00",
                "duration_minutes": 30,
                "description": None,
                "location": None,
                "action": "edit"
            }
        }


class CommunicationEdit(BaseModel):
    """Edit operations for communications."""
    email_subject: Optional[str] = Field(default=None, description="Edited email subject")
    email_body: Optional[str] = Field(default=None, description="Edited email body (HTML)")
    whatsapp_message: Optional[str] = Field(default=None, description="Edited WhatsApp message")

    class Config:
        json_schema_extra = {
            "example": {
                "email_subject": "Your Lab Results - Action Required",
                "email_body": "<html><body>Updated content...</body></html>",
                "whatsapp_message": "Hi! Your results are ready. Please check email."
            }
        }


class EnhancedExecutionApproval(BaseModel):
    """Enhanced approval payload with typed edits for all components."""
    is_approved: bool = Field(..., description="Whether doctor approved the plan")
    
    # Doctor notes for audit trail
    doctor_notes: Optional[str] = Field(
        default=None,
        description="Doctor's notes on approval or changes made (for audit)"
    )
    
    # Specific typed edits for each component
    rx_edits: Optional[List[PrescriptionEdit]] = Field(
        default=None,
        description="List of prescription edits (index-based)"
    )
    
    comms_edits: Optional[CommunicationEdit] = Field(
        default=None,
        description="Communication text edits (email/WhatsApp)"
    )
    
    calendar_edits: Optional[List[CalendarEventEdit]] = Field(
        default=None,
        description="List of calendar event edits (index-based)"
    )
    
    icd10_overrides: Optional[List[ICD10Code]] = Field(
        default=None,
        description="Override or add ICD-10 codes if needed"
    )
    
    # Backward compatibility
    doctor_edits: Optional[dict] = Field(
        default=None,
        description="(Deprecated) Legacy untyped edits - use specific fields above"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "is_approved": True,
                "doctor_notes": "Reduced dosage due to patient weight. Added allergy warning to communications.",
                "rx_edits": [
                    {
                        "index": 0,
                        "dosage": "250mg",
                        "frequency": "twice_daily",
                        "notes": "Reduced for weight. Monitor for side effects.",
                        "action": "edit"
                    }
                ],
                "comms_edits": {
                    "email_subject": "Your Medication Plan - Important Safety Information",
                    "email_body": None,
                    "whatsapp_message": "⚠️ Important: Allergy warning added. See email."
                },
                "calendar_edits": [
                    {
                        "index": 0,
                        "start_time": "2025-01-16T10:00:00",
                        "action": "edit"
                    }
                ],
                "icd10_overrides": None,
                "doctor_edits": None
            }
        }


# Keep old ExecutionApproval for backward compatibility
class ExecutionApproval(EnhancedExecutionApproval):
    """Alias for backward compatibility. Use EnhancedExecutionApproval for new code."""
    pass


# ============================================================================
# Rejection Feedback & Re-Analysis
# ============================================================================

class RejectionFeedback(BaseModel):
    """Structured feedback for workflow rejection (FHIR-inspired)."""
    
    # Core Rejection Metadata
    rejection_category: Literal[
        "clinical_safety",
        "documentation_error", 
        "regulatory_compliance",
        "communication_failure",
        "other"
    ] = Field(..., description="Primary reason category")
    
    severity: Literal["critical", "high", "medium", "low"] = Field(
        ..., 
        description="Clinical impact severity (critical = patient harm risk)"
    )
    
    affected_components: List[Literal[
        "diagnosis",
        "icd10_codes",
        "prescriptions",
        "follow_up_plan",
        "referrals",
        "patient_communications",
        "calendar_events"
    ]] = Field(
        ...,
        description="Which workflow outputs need re-analysis"
    )
    
    # Detailed Clinical Feedback
    clinical_rationale: str = Field(
        ...,
        min_length=10,
        description="Doctor's clinical reasoning for rejection (required for audit trail)"
    )
    
    specific_errors: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Granular error details (e.g., [{'field': 'rx_plan[0].dosage', 'issue': 'Exceeds max safe dose'}])"
    )
    
    # Corrective Guidance for Re-Analysis
    required_corrections: Optional[str] = Field(
        default=None,
        description="Explicit instructions for AI agents (e.g., 'Patient has CKD stage 3, adjust metformin dose')"
    )
    
    additional_context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Extra clinical data for re-analysis (labs, imaging results, updated vitals)"
    )
    
    # Regulatory/Audit Fields
    rejection_timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    rejecting_physician_id: str = Field(..., description="Doctor NPI or system ID")
    regulatory_flags: List[str] = Field(
        default_factory=list,
        description="Compliance issues (e.g., ['missing_prior_auth', 'dea_violation'])"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "rejection_category": "clinical_safety",
                "severity": "high",
                "affected_components": ["prescriptions", "patient_communications"],
                "clinical_rationale": "Patient has Stage 3 CKD. Metformin dose must be reduced to 500mg BID max.",
                "specific_errors": [
                    {"field": "rx_plan[0].dosage", "issue": "1000mg exceeds safe renal dose"}
                ],
                "required_corrections": "Patient eGFR 45. Reduce metformin to 500mg BID. Add renal function monitoring note.",
                "additional_context": {"eGFR": "45", "creatinine": "1.8"},
                "rejecting_physician_id": "doc_456",
                "regulatory_flags": []
            }
        }


class RejectionRequest(BaseModel):
    """API request payload for plan rejection."""
    rejection_feedback: RejectionFeedback = Field(
        ...,
        description="Structured rejection feedback from physician"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "rejection_feedback": {
                    "rejection_category": "clinical_safety",
                    "severity": "high",
                    "affected_components": ["prescriptions"],
                    "clinical_rationale": "Dosage too high for patient weight",
                    "rejecting_physician_id": "doc_123"
                }
            }
        }
