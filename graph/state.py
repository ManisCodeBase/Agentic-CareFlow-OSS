"""
LangGraph State definition using Pydantic BaseModel.
Replaces TypedDict with Pydantic for type safety, validation, and serialization.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from schemas.medical import (
    SOAPNote,
    ICD10Code,
    PrescriptionItem,
    CalendarEvent,
    CommunicationDrafts,
    PatientContext,
    RejectionFeedback,
)


class AgentState(BaseModel):
    """
    Unified state for all LangGraph agents.
    
    This Pydantic model replaces TypedDict, providing:
    - Type validation and coercion
    - Automatic serialization/deserialization
    - Field constraints and defaults
    - IDE autocompletion support
    """

    # ========================================================================
    # Input Phase - Immutable after ingestion
    # ========================================================================
    consultation_id: str = Field(
        ...,
        description="Unique consultation session ID from Mobile App"
    )
    thread_id: str = Field(
        ...,
        description="LangGraph thread ID for persistence and resumption"
    )
    patient_id: str = Field(
        ...,
        description="Patient identifier"
    )
    doctor_id: str = Field(
        ...,
        description="Consulting physician identifier"
    )
    soap_note: SOAPNote = Field(
        ...,
        description="Structured SOAP note from clinical consultation"
    )
    patient_context: Optional[PatientContext] = Field(
        default=None,
        description="Patient demographic and contact information"
    )
    created_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat(),
        description="Timestamp when consultation was created"
    )

    # ========================================================================
    # Validation Phase - Coder Agent Output
    # ========================================================================
    icd10_codes: List[ICD10Code] = Field(
        default_factory=list,
        description="Validated ICD-10 diagnosis codes from RAG retrieval"
    )
    billing_flags: List[str] = Field(
        default_factory=list,
        description="Warnings or flags for billing/compliance (e.g., specificity warnings)"
    )
    coder_error: Optional[str] = Field(
        default=None,
        description="Error message if coder agent fails (graceful degradation)"
    )

    # ========================================================================
    # Drafting Phase - Parallel Agent Outputs
    # ========================================================================
    rx_plan: List[PrescriptionItem] = Field(
        default_factory=list,
        description="Structured prescription plan from Pharmacist Agent"
    )
    pharmacy_error: Optional[str] = Field(
        default=None,
        description="Error message if Pharmacist Agent fails"
    )

    comms_draft: Optional[CommunicationDrafts] = Field(
        default=None,
        description="Email, WhatsApp, and PDF drafts from Comms Agent"
    )
    comms_error: Optional[str] = Field(
        default=None,
        description="Error message if Comms Agent fails"
    )

    calendar_plan: List[CalendarEvent] = Field(
        default_factory=list,
        description="Follow-up appointments and referral events from Scheduler Agent"
    )
    scheduler_error: Optional[str] = Field(
        default=None,
        description="Error message if Scheduler Agent fails"
    )

    # ========================================================================
    # Human-in-the-Loop Phase - Doctor Review & Approval
    # ========================================================================
    is_approved: bool = Field(
        default=False,
        description="Whether doctor has approved the plan for execution"
    )
    is_rejected: bool = Field(
        default=False,
        description="Whether doctor has rejected the plan and provided feedback"
    )
    rejection_feedback: Optional[RejectionFeedback] = Field(
        default=None,
        description="Structured rejection feedback from physician for re-analysis"
    )
    doctor_edits: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Doctor's edits/overrides to any draft (e.g., {'email_body': 'Updated text'})"
    )
    approval_timestamp: Optional[str] = Field(
        default=None,
        description="Timestamp when doctor approved the plan"
    )
    rejection_timestamp: Optional[str] = Field(
        default=None,
        description="Timestamp when doctor rejected the plan"
    )
    revision_count: int = Field(
        default=0,
        description="Number of times workflow was re-run after rejection"
    )
    revision_history: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Audit trail of all rejections and re-analyses"
    )
    auto_retry_count: int = Field(
        default=0,
        description="Number of automatic re-analysis attempts"
    )
    max_auto_retries: int = Field(
        default=2,
        description="Maximum allowed auto-retries before escalation"
    )
    requires_escalation: bool = Field(
        default=False,
        description="Critical rejection requiring senior physician review"
    )
    agents_to_rerun: List[str] = Field(
        default_factory=list,
        description="List of agent names to re-run during targeted re-analysis"
    )

    # ========================================================================
    # Execution Phase - Side Effects & Results
    # ========================================================================
    execution_results: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Results of executing side effects (emails sent, SMS sent, etc.)"
    )
    execution_error: Optional[str] = Field(
        default=None,
        description="Error message if execution fails"
    )
    execution_timestamp: Optional[str] = Field(
        default=None,
        description="Timestamp when execution completed"
    )

    # ========================================================================
    # Metadata
    # ========================================================================
    status: str = Field(
        default="ingested",
        description="Current workflow status (ingested, validating, drafting, awaiting_approval, executing, completed, failed)"
    )
    error_log: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Log of all errors encountered during workflow"
    )

    class Config:
        """Pydantic configuration for AgentState."""
        # Allow arbitrary types for complex objects (if needed)
        arbitrary_types_allowed = True
        
        # JSON schema generation
        json_schema_extra = {
            "description": "Complete workflow state managed by LangGraph"
        }

    # ========================================================================
    # Helper Methods
    # ========================================================================

    def has_errors(self) -> bool:
        """Check if any agent encountered errors."""
        return bool(
            self.coder_error
            or self.pharmacy_error
            or self.comms_error
            or self.scheduler_error
            or self.execution_error
        )

    def get_errors(self) -> List[str]:
        """Retrieve all error messages."""
        errors = []
        if self.coder_error:
            errors.append(f"Coder: {self.coder_error}")
        if self.pharmacy_error:
            errors.append(f"Pharmacy: {self.pharmacy_error}")
        if self.comms_error:
            errors.append(f"Comms: {self.comms_error}")
        if self.scheduler_error:
            errors.append(f"Scheduler: {self.scheduler_error}")
        if self.execution_error:
            errors.append(f"Execution: {self.execution_error}")
        return errors

    def apply_doctor_edits(self) -> None:
        """
        Apply doctor's edits to relevant fields.
        Mutates state in place.
        """
        if not self.doctor_edits:
            return

        edits = self.doctor_edits

        # Apply edits to communications if present
        if self.comms_draft:
            if "email_subject" in edits:
                self.comms_draft.email_subject = edits["email_subject"]
            if "email_body" in edits:
                self.comms_draft.email_body = edits["email_body"]
            if "whatsapp_message" in edits:
                self.comms_draft.whatsapp_message = edits["whatsapp_message"]

        # Apply edits to prescriptions if present
        if "rx_plan" in edits and isinstance(edits["rx_plan"], list):
            self.rx_plan = [
                PrescriptionItem(**item) if isinstance(item, dict) else item
                for item in edits["rx_plan"]
            ]

        # Apply edits to calendar events if present
        if "calendar_plan" in edits and isinstance(edits["calendar_plan"], list):
            self.calendar_plan = [
                CalendarEvent(**item) if isinstance(item, dict) else item
                for item in edits["calendar_plan"]
            ]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize state to dictionary for API responses or database storage."""
        return self.model_dump(by_alias=False, exclude_none=False)

    def to_json(self) -> str:
        """Serialize state to JSON string."""
        return self.model_dump_json(exclude_none=False, indent=2)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AgentState":
        """Deserialize state from dictionary."""
        return cls(**data)
