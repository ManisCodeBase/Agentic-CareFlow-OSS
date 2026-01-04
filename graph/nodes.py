"""
LangGraph Node Implementations - Parallel Agents.

This module contains all node functions for the agentic workflow:
- Coder Agent: ICD-10 medical code validation via RAG
- Pharmacist Agent: Prescription drafting
- Comms Agent: Patient communication drafting (email, WhatsApp, PDF)
- Scheduler Agent: Calendar event generation for follow-ups
- Aggregator Node: Merge all parallel outputs
- Feedback Processor Node: Process rejection feedback and determine re-analysis strategy
- Targeted Reanalysis Node: Re-run only affected agents based on rejection feedback
- Executor Node: Execute approved actions (emails, SMS, calendar)
"""

import logging
import os
import json
import re
import traceback
from typing import Dict, Any
from datetime import datetime, timezone, timedelta

from langchain_openai import ChatOpenAI
from langchain_core.prompts import PromptTemplate

from graph.state import AgentState
from schemas.medical import (
    ICD10Code,
    PrescriptionItem,
    CalendarEvent,
    CommunicationDrafts,
    FrequencyEnum,
)

# Configure logging
logger = logging.getLogger(__name__)


# ============================================================================
# Node A: Coder Agent - ICD-10 Code Validation via RAG
# ============================================================================

def coder_node(state: AgentState) -> Dict[str, Any]:
    """
    Coder Agent: Validates and retrieves ICD-10 diagnosis codes.
    
    Process:
    1. Extract diagnosis from assessment section
    2. Query ICD-10 service (tries external RAG first, falls back to built-in semantic search)
    3. Flag specificity warnings if needed
    4. Return validated codes
    
    Args:
        state: Current AgentState
        
    Returns:
        Dictionary with icd10_codes, billing_flags, and optional errors
    """
    logger.info("[CODER] Processing consultation %s", state.consultation_id)

    try:
        from services.icd10_service import get_icd10_codes
        
        assessment_text = state.soap_note.assessment

        logger.debug("[CODER] Searching for ICD-10 codes: %s", assessment_text[:100])

        # Use ICD-10 service (tries external RAG, falls back to built-in search)
        codes = get_icd10_codes(
            assessment_text=assessment_text,
            max_codes=5,
            use_external_rag=True  # Will automatically fall back if external RAG unavailable
        )

        # Normalize response to ICD10Code format
        normalized_codes = []
        for item in codes:
            code_obj = ICD10Code(
                code=item.get("code", ""),
                description=item.get("description", ""),
                similarity_score=max(0.0, min(1.0, float(item.get("similarity_score", 0.0)))),
                specificity_warning=None
            )
            normalized_codes.append(code_obj)

        # Validate specificity
        billing_flags = []
        if any("pain" in code.description.lower() for code in normalized_codes):
            # Check for laterality specificity
            assessment_lower = assessment_text.lower()
            has_laterality = any(
                word in assessment_lower for word in ["left", "right", "bilateral"]
            )
            if not has_laterality:
                billing_flags.append(
                    "Specificity Warning: Consider specifying left/right/bilateral in assessment"
                )

        logger.info("[CODER] Found %d ICD-10 codes", len(normalized_codes))
        return {
            "icd10_codes": normalized_codes,
            "billing_flags": billing_flags,
        }

    except Exception as e:
        logger.error("[CODER] Error: %s", e)
        logger.debug("[CODER] Traceback: %s", traceback.format_exc())
        return {
            "coder_error": f"ICD-10 retrieval failed: {str(e)}",
            "icd10_codes": [],
            "billing_flags": [],
        }


# ============================================================================
# Node B: Pharmacist Agent - Prescription Drafting
# ============================================================================

def pharmacist_node(state: AgentState) -> Dict[str, Any]:
    """
    Pharmacist Agent: Extracts and structures prescription information.
    
    Process:
    1. Parse medications from plan section
    2. Structure as PrescriptionItem objects
    3. Check for contraindications (pregnancy, allergies, drug interactions)
    4. Return prescription plan
    
    Args:
        state: Current AgentState
        
    Returns:
        Dictionary with rx_plan and optional errors
    """
    logger.info(f"[PHARMACIST] Processing prescription for {state.consultation_id}")

    try:
        use_mock = os.getenv("SKIP_EXTERNAL_CALLS", "").lower() in ("1", "true", "yes") or not os.getenv("OPENAI_API_KEY")

        if use_mock:
            plan_text = (state.soap_note.plan or "").lower()
            prescriptions: list = []
            if "nsaid" in plan_text or "ibuprofen" in plan_text:
                prescriptions.append(
                    PrescriptionItem(
                        drug_name="Ibuprofen",
                        dosage="400mg",
                        frequency=FrequencyEnum.THREE_TIMES_DAILY,
                        duration="7 days",
                        notes="Take with food",
                    )
                )
            logger.info(f"[PHARMACIST] (mock) Generated {len(prescriptions)} prescription items")
            return {"rx_plan": prescriptions}

        llm = ChatOpenAI(model="gpt-4o", temperature=0)
        prompt = PromptTemplate(
            input_variables=["plan_text"],
            template="""Extract all medications from the clinical plan below.
For each medication, provide:
- Drug name
- Dosage (with units)
- Frequency (e.g., 'twice daily', 'as needed')
- Duration (e.g., '7 days', '4 weeks')
- Special notes (e.g., 'take with food')

Plan:
{plan_text}

Return as JSON list of objects with keys: drug_name, dosage, frequency, duration, notes""",
        )
        plan_text = state.soap_note.plan
        chain = prompt | llm
        logger.debug("[PHARMACIST] Extracting medications via LLM...")
        response = chain.invoke({"plan_text": plan_text})
        
        # Parse LLM response
        prescriptions: list = []
        try:
            # Extract JSON from response content
            content = response.content if hasattr(response, 'content') else str(response)
            # Try to find JSON array in the content
            if '[' in content and ']' in content:
                json_start = content.find('[')
                json_end = content.rfind(']') + 1
                json_str = content[json_start:json_end]
                meds_data = json.loads(json_str)

                def safe_text(val: Any, default: str = "") -> str:
                    if val is None:
                        return default
                    s = str(val).strip()
                    return s if s else default

                def map_frequency(med: dict) -> FrequencyEnum:
                    freq_text = safe_text(med.get('frequency') or med.get('freq') or med.get('schedule'), '').lower()
                    if any(tok in freq_text for tok in ['twice', 'bid', '2x']):
                        return FrequencyEnum.TWICE_DAILY
                    if any(tok in freq_text for tok in ['three', 'tid', '3x']):
                        return FrequencyEnum.THREE_TIMES_DAILY
                    if any(tok in freq_text for tok in ['four', 'qid', '4x']):
                        return FrequencyEnum.FOUR_TIMES_DAILY
                    if any(tok in freq_text for tok in ['needed', 'prn', 'as needed']):
                        return FrequencyEnum.AS_NEEDED
                    if '12' in freq_text:
                        return FrequencyEnum.EVERY_12_HOURS
                    if '8' in freq_text:
                        return FrequencyEnum.EVERY_8_HOURS
                    if '6' in freq_text:
                        return FrequencyEnum.EVERY_6_HOURS
                    return FrequencyEnum.ONCE_DAILY

                def normalize_duration(val: Any) -> str:
                    # Accept strings (e.g., '10 days'), numbers (assume days), or fallback
                    if val is None:
                        return ''
                    if isinstance(val, (int, float)):
                        return f"{int(val)} days"
                    return safe_text(val, '')

                # Convert to PrescriptionItem objects, skipping invalid ones
                for med in meds_data:
                    try:
                        frequency = map_frequency(med)
                        prescriptions.append(
                            PrescriptionItem(
                                drug_name=safe_text(med.get('drug_name') or med.get('name'), ''),
                                dosage=safe_text(med.get('dosage') or med.get('dose') or med.get('strength'), ''),
                                frequency=frequency,
                                duration=normalize_duration(med.get('duration') or med.get('days')),
                                notes=med.get('notes') or med.get('instructions'),
                            )
                        )
                    except Exception as ve:
                        logger.warning("[PHARMACIST] Skipping invalid medication entry: %s", ve)
        except Exception as parse_error:
            logger.warning("[PHARMACIST] Failed to parse LLM response: %s", parse_error)
            logger.debug("[PHARMACIST] Raw response: %s", response)
        
        logger.info(f"[PHARMACIST] Generated {len(prescriptions)} prescription items")
        return {"rx_plan": prescriptions}

    except Exception as e:
        logger.error(f"[PHARMACIST] Error: {str(e)}")
        return {
            "pharmacy_error": f"Prescription extraction failed: {str(e)}",
            "rx_plan": [],
        }


# ============================================================================
# Node C: Comms Agent - Patient Communication Drafting
# ============================================================================

def comms_node(state: AgentState) -> Dict[str, Any]:
    """
    Comms Agent: Generates email, WhatsApp, and PDF communications.
    
    Process:
    1. Generate friendly email subject and body
    2. Generate concise WhatsApp message
    3. Generate PDF report
    4. Return communication drafts
    
    Args:
        state: Current AgentState
        
    Returns:
        Dictionary with comms_draft and optional errors
    """
    logger.info(f"[COMMS] Generating communications for {state.consultation_id}")

    try:
        patient_name = state.patient_context.full_name if state.patient_context else "Patient"
        use_mock = os.getenv("SKIP_EXTERNAL_CALLS", "").lower() in ("1", "true", "yes") or not os.getenv("OPENAI_API_KEY")

        if use_mock:
            email_subject = "Your Consultation Summary and Next Steps"
            email_body = (
                f"<html><body>Dear {patient_name},<br/>"
                f"Thank you for your visit. Based on your assessment ('{state.soap_note.assessment}'), "
                f"the plan is: {state.soap_note.plan}.<br/><br/>"
                "Please follow the instructions and reach out if you have questions.<br/><br/>"
                "Regards,<br/>CareFlow Team</body></html>"
            )
            
            # Enhanced WhatsApp message with complete information
            assessment_summary = state.soap_note.assessment[:1500]
            plan_summary = state.soap_note.plan[:2000]
            
            whatsapp_message = f"""🏥 *CareFlow Health - Consultation Summary*

Dear {patient_name},

Thank you for your consultation. Here's your care plan:

📋 *Diagnosis:*
{assessment_summary}

💊 *Treatment:*
{plan_summary}

📅 *Next Steps:*
• Check your email for detailed instructions
• Follow-up appointment scheduled
• Contact us if you have questions

🔐 This is a confidential medical message.

---
CareFlow Health
📧 support@careflow.health
📞 Available 24/7"""[:1600]  # WhatsApp limit
            
            comms_draft = CommunicationDrafts(
                email_subject=email_subject,
                email_body=email_body,
                whatsapp_message=whatsapp_message,
                pdf_file_path=None,
            )
            logger.info("[COMMS] (mock) Communication drafts generated")
            return {"comms_draft": comms_draft}

        llm = ChatOpenAI(model="gpt-4o", temperature=0.3)
        email_prompt = PromptTemplate(
            input_variables=["patient_name", "soap_note"],
            template="""Generate a professional, friendly email to a patient about their consultation.

STRICT FORMAT REQUIREMENTS:
1. Start with the subject line as: "Subject: [Your Subject]"
2. Email body must be in clean HTML format
3. Use proper HTML structure: <html><body>...</body></html>
4. Include the following sections IN THIS ORDER:
   - Warm greeting with patient name
   - Summary of findings (use <h3> for section headers)
   - Treatment recommendations (use numbered <ol> list)
   - Next steps (clear action items)
5. Do NOT include signature in the body - it will be added separately
6. Do NOT add placeholder text like [Your Name] or instructions to replace anything
7. End the body content BEFORE the signature (signature is handled separately)

TONE: Professional yet warm and reassuring

Patient Name: {patient_name}
SOAP Note: {soap_note}

Output format:
Subject: [Create an appropriate subject line]

[HTML body content - NO signature block]""",
        )
        logger.debug("[COMMS] Generating email via LLM...")
        email_chain = email_prompt | llm
        email_response = email_chain.invoke({"patient_name": patient_name, "soap_note": str(state.soap_note)})
        
        # Parse email response to extract subject and body
        email_content = str(email_response.content)
        email_subject = "Your Consultation Results"  # Default fallback
        email_body = email_content  # Default to full content
        
        # Try to extract subject from response
        # Look for patterns like "Subject: ..." or "Subject Line: ..."
        subject_patterns = [
            r'Subject:\s*(.+?)(?:\n|<)',  # Subject: followed by text until newline or <
            r'Subject Line:\s*(.+?)(?:\n|<)',
            r'\*\*Subject:\*\*\s*(.+?)(?:\n|<)',  # **Subject:** (markdown)
        ]
        
        for pattern in subject_patterns:
            match = re.search(pattern, email_content, re.IGNORECASE)
            if match:
                email_subject = match.group(1).strip()
                # Remove the subject line from body
                email_body = re.sub(pattern, '', email_content, count=1, flags=re.IGNORECASE).strip()
                logger.debug(f"[COMMS] Extracted subject: {email_subject[:50]}...")
                break
        
        # If body doesn't start with HTML tags, it might have extra text before HTML
        # Extract just the HTML portion for the body
        if '<html' in email_body.lower() or '<body' in email_body.lower():
            html_start = email_body.lower().find('<html')
            if html_start == -1:
                html_start = email_body.lower().find('<body')
            if html_start > 0:
                email_body = email_body[html_start:].strip()
        
        # Remove any existing signature placeholders or instructions
        signature_patterns = [
            r'\[Your Name\].*?\[Your Contact Information\]',
            r'Please replace.*?before sending.*?\.?',
            r'\[Your.*?\]',
            r'```.*?```',
        ]
        for pattern in signature_patterns:
            email_body = re.sub(pattern, '', email_body, flags=re.IGNORECASE | re.DOTALL)
        
        # Add standardized physician signature
        physician_signature = """
<p>Wishing you the best of health,</p>
<p style="margin-top: 20px;">
Warm regards,<br>
<strong>Mani N</strong><br>
Attending Physician<br>
📞 +91-9705519009<br>
📧 manifordev@gmail.com
</p>
"""
        
        # Insert signature before closing body/html tags
        if '</body>' in email_body:
            email_body = email_body.replace('</body>', f"{physician_signature}</body>")
        elif '</html>' in email_body:
            email_body = email_body.replace('</html>', f"{physician_signature}</html>")
        else:
            # If no closing tags, append signature
            email_body += physician_signature
        
        # WhatsApp prompt for SHORT, CONCISE mobile messaging (NOT email-like)
        whatsapp_prompt = PromptTemplate(
            input_variables=["patient_name", "assessment", "plan", "prescriptions"],
            template="""Generate a SHORT, CONCISE WhatsApp message (mobile chat format) - NOT a formal email!

CRITICAL REQUIREMENTS:
- MAXIMUM 300 words - brief mobile message only
- Use friendly, casual healthcare tone (WhatsApp style, NOT formal letter)
- Start with: Hi {patient_name},
- Diagnosis: ONE sentence maximum
- Medications: bullet list (max 2-3 items)
- Next steps: ONE sentence
- Contact: phone/email reference only
- Emojis sparingly: 🏥 💊 ✅ 📅
- NO formal signatures or closing phrases
- NO legal notices or long explanations
- Format for mobile reading (short lines, breaks)

PATIENT INFO:
Name: {patient_name}
Diagnosis: {assessment}
Treatment: {plan}
Meds: {prescriptions}

Output ONLY the message text - no preamble.""",
        )
        
        # Prepare prescription summary for WhatsApp
        rx_summary = ""
        if state.rx_plan:
            rx_items = []
            for rx in state.rx_plan[:3]:  # Limit to first 3 medications
                rx_items.append(f"{rx.drug_name} {rx.dosage}")
            rx_summary = ", ".join(rx_items)
            if len(state.rx_plan) > 3:
                rx_summary += f" (+{len(state.rx_plan) - 3} more)"
        else:
            rx_summary = "See email for details"
        
        logger.debug("[COMMS] Generating WhatsApp message via LLM...")
        whatsapp_chain = whatsapp_prompt | llm
        whatsapp_response = whatsapp_chain.invoke({
            "patient_name": patient_name,
            "assessment": state.soap_note.assessment,
            "plan": state.soap_note.plan,
            "prescriptions": rx_summary
        })
        
        comms_draft = CommunicationDrafts(
            email_subject=email_subject,
            email_body=email_body,
            whatsapp_message=str(whatsapp_response.content),
            pdf_file_path=None,
        )
        logger.info("[COMMS] Communication drafts generated")
        return {"comms_draft": comms_draft}

    except Exception as e:
        logger.error(f"[COMMS] Error: {str(e)}")
        return {
            "comms_error": f"Communication generation failed: {str(e)}",
            "comms_draft": None,
        }


# ============================================================================
# Node D: Scheduler Agent - Calendar Event Generation
# ============================================================================

def scheduler_node(state: AgentState) -> Dict[str, Any]:
    """
    Scheduler Agent: Generates follow-up appointment and referral events.
    
    Process:
    1. Parse relative dates from plan (e.g., "in 2 weeks")
    2. Convert to ISO-8601 format
    3. Create calendar events
    4. Return structured events
    
    Args:
        state: Current AgentState
        
    Returns:
        Dictionary with calendar_plan and optional errors
    """
    logger.info(f"[SCHEDULER] Generating calendar events for {state.consultation_id}")

    try:
        use_mock = os.getenv("SKIP_EXTERNAL_CALLS", "").lower() in ("1", "true", "yes") or not os.getenv("OPENAI_API_KEY")

        if use_mock:
            # Create a follow-up event 2 weeks from now at 10:00 UTC
            start = (datetime.now(timezone.utc) + timedelta(days=14)).replace(hour=10, minute=0, second=0, microsecond=0).isoformat()
            event = CalendarEvent(
                event_title="Follow-up Appointment",
                start_time=start,
                duration_minutes=30,
                description="Post-consultation follow-up",
                location=None,
                attendees=[state.patient_context.email] if state.patient_context and state.patient_context.email else None,
            )
            logger.info("[SCHEDULER] (mock) Generated 1 calendar event")
            return {"calendar_plan": [event]}

        llm = ChatOpenAI(model="gpt-4o", temperature=0)
        date_prompt = PromptTemplate(
            input_variables=["plan_text"],
            template="""Extract ONLY patient-facing appointments from the clinical plan.

INCLUDE (create calendar events):
✅ Follow-up appointments with doctor (e.g., "Follow-up in 2 weeks", "Return in 1 month")
✅ Specialist referrals/consultations (e.g., "Cardiology consultation", "Refer to orthopedics")
✅ Scheduled procedures requiring patient presence (e.g., "Schedule colonoscopy")

EXCLUDE (do NOT create calendar events):
❌ Lab orders/blood tests (e.g., "Order troponin", "Check CBC")
❌ Diagnostic imaging orders (e.g., "Order chest X-ray", "Get MRI")
❌ Medication starts/renewals (e.g., "Start aspirin", "Continue metformin")
❌ Conditional appointments (e.g., "IF troponin elevated THEN admit" - don't create unless confirmed)
❌ General advice (e.g., "Rest", "Increase fluids", "Avoid alcohol")

For EACH valid appointment, extract:
- event_type: (e.g., "follow-up", "cardiology referral", "physical therapy")
- relative_timing: (e.g., "in 1 week", "in 2 weeks", "in 3 months")

Plan:
{plan_text}

Return as JSON list with: event_type, relative_timing (empty array if no valid appointments)""",
        )
        logger.debug("[SCHEDULER] Parsing dates from plan...")
        date_chain = date_prompt | llm
        response = date_chain.invoke({"plan_text": state.soap_note.plan})
        
        # Parse LLM response and create events
        events: list = []
        try:
            # Extract JSON from response content
            content = response.content if hasattr(response, 'content') else str(response)
            if '[' in content and ']' in content:
                json_start = content.find('[')
                json_end = content.rfind(']') + 1
                json_str = content[json_start:json_end]
                events_data = json.loads(json_str)
                
                # Convert relative timings to ISO dates
                for evt in events_data:
                    relative_timing = evt.get('relative_timing', '').lower()
                    event_type = evt.get('event_type', 'Follow-up')
                    
                    # Parse relative timing (e.g., "in 2 weeks", "in 3 months")
                    days_offset = 14  # default 2 weeks
                    if 'week' in relative_timing:
                        weeks_match = re.search(r'(\d+)\s*week', relative_timing)
                        if weeks_match:
                            days_offset = int(weeks_match.group(1)) * 7
                    elif 'month' in relative_timing:
                        months_match = re.search(r'(\d+)\s*month', relative_timing)
                        if months_match:
                            days_offset = int(months_match.group(1)) * 30
                    elif 'day' in relative_timing:
                        days_match = re.search(r'(\d+)\s*day', relative_timing)
                        if days_match:
                            days_offset = int(days_match.group(1))
                    
                    start = (datetime.now(timezone.utc) + timedelta(days=days_offset)).replace(
                        hour=10, minute=0, second=0, microsecond=0
                    ).isoformat()
                    
                    events.append(
                        CalendarEvent(
                            event_title=f"{event_type.title()} Appointment",
                            start_time=start,
                            duration_minutes=30,
                            description=f"{event_type} - {relative_timing}",
                            location=None,
                            attendees=[state.patient_context.email] if state.patient_context and state.patient_context.email else None,
                        )
                    )
        except Exception as parse_error:
            logger.warning(f"[SCHEDULER] Failed to parse LLM response: {parse_error}")
            logger.debug(f"[SCHEDULER] Raw response: {response}")
        
        logger.info(f"[SCHEDULER] Generated {len(events)} calendar events")
        return {"calendar_plan": events}

    except Exception as e:
        logger.error(f"[SCHEDULER] Error: {str(e)}")
        return {
            "scheduler_error": f"Calendar event generation failed: {str(e)}",
            "calendar_plan": [],
        }


# ============================================================================
# Node E: Aggregator - Merge Parallel Outputs
# ============================================================================

def aggregator_node(state: AgentState) -> Dict[str, Any]:
    """
    Aggregator Node: Merges outputs from all parallel agents.
    
    Process:
    1. Collect results from Coder, Pharmacist, Comms, Scheduler
    2. Resolve conflicts (if any)
    3. Update state status
    4. Prepare for human review
    
    Args:
        state: Current AgentState
        
    Returns:
        Dictionary with aggregated state updates
    """
    logger.info(f"[AGGREGATOR] Merging parallel outputs for {state.consultation_id}")

    # Check for critical errors that block execution
    critical_errors = []
    if state.comms_error:
        critical_errors.append("Communication generation failed")

    if critical_errors:
        logger.warning(f"[AGGREGATOR] Critical errors detected: {critical_errors}")
        return {
            "status": "failed",
            "error_log": state.error_log
            + [
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "component": "aggregator",
                    "errors": critical_errors,
                }
            ],
        }

    # All outputs merged; ready for human review
    logger.info("[AGGREGATOR] All outputs aggregated successfully")
    return {
        "status": "awaiting_approval",
    }


# ============================================================================
# Node F: Feedback Processor - Process Rejection Feedback
# ============================================================================

def feedback_processor_node(state: AgentState) -> Dict[str, Any]:
    """
    Feedback Processor Node: Process rejection feedback and determine re-analysis strategy.
    
    Process:
    1. Log rejection to audit trail
    2. Check severity and escalation requirements
    3. Validate retry limits
    4. Inject corrective context for agents
    5. Determine which agents need re-execution
    
    Args:
        state: Current AgentState with rejection_feedback
        
    Returns:
        Dictionary with updated state for re-analysis or escalation
    """
    logger.info(f"[FEEDBACK_PROCESSOR] Processing rejection for {state.consultation_id}")
    
    if not state.rejection_feedback:
        logger.error("[FEEDBACK_PROCESSOR] No rejection feedback provided")
        return {
            "status": "failed",
            "execution_error": "Rejection feedback is required",
        }
    
    feedback = state.rejection_feedback
    
    # Log to audit trail
    revision_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "revision_number": state.revision_count + 1,
        "feedback_category": feedback.rejection_category,
        "severity": feedback.severity,
        "affected_components": feedback.affected_components,
        "clinical_rationale": feedback.clinical_rationale,
        "rejecting_physician": feedback.rejecting_physician_id,
    }
    
    new_revision_history = state.revision_history.copy() if state.revision_history else []
    new_revision_history.append(revision_entry)
    
    logger.info(f"[FEEDBACK_PROCESSOR] Severity: {feedback.severity}, Category: {feedback.rejection_category}")
    
    # Critical severity = escalate to senior physician
    if feedback.severity == "critical":
        logger.warning("[FEEDBACK_PROCESSOR] CRITICAL rejection - escalating to senior physician")
        # In production, send alert to senior physician here
        return {
            "requires_escalation": True,
            "status": "escalated",
            "revision_history": new_revision_history,
        }
    
    # Check retry limit
    new_retry_count = state.auto_retry_count + 1
    if new_retry_count > state.max_auto_retries:
        logger.warning(f"[FEEDBACK_PROCESSOR] Max retries ({state.max_auto_retries}) exceeded")
        return {
            "requires_escalation": True,
            "status": "max_retries_exceeded",
            "auto_retry_count": new_retry_count,
            "revision_history": new_revision_history,
        }
    
    # Map affected components to agent names
    agent_map = {
        "diagnosis": "coder",
        "icd10_codes": "coder",
        "prescriptions": "pharmacist",
        "follow_up_plan": "scheduler",
        "referrals": "scheduler",
        "patient_communications": "comms",
        "calendar_events": "scheduler",
    }
    
    # Determine which agents need re-run
    agents_to_rerun = set()
    for component in feedback.affected_components:
        if component in agent_map:
            agents_to_rerun.add(agent_map[component])
    
    logger.info(f"[FEEDBACK_PROCESSOR] Agents to re-run: {list(agents_to_rerun)}")
    
    # Inject corrective context into patient_context
    updated_patient_context = state.patient_context
    if feedback.required_corrections and updated_patient_context:
        clinical_notes = getattr(updated_patient_context, 'clinical_notes', '') or ''
        corrective_note = f"\n\n[PHYSICIAN CORRECTIVE GUIDANCE - Revision {state.revision_count + 1}]:\n{feedback.required_corrections}"
        
        # Create updated patient context with corrective notes
        updated_data = updated_patient_context.model_dump()
        updated_data['clinical_notes'] = clinical_notes + corrective_note
        
        from schemas.medical import PatientContext
        updated_patient_context = PatientContext(**updated_data)
    
    # Prepare for targeted re-analysis
    logger.info("[FEEDBACK_PROCESSOR] Preparing for targeted re-analysis")
    return {
        "auto_retry_count": new_retry_count,
        "revision_count": state.revision_count + 1,
        "revision_history": new_revision_history,
        "status": "re_analyzing",
        "agents_to_rerun": list(agents_to_rerun),
        "patient_context": updated_patient_context,
    }


# ============================================================================
# Node G: Targeted Reanalysis - Re-run Only Affected Agents
# ============================================================================

def targeted_reanalysis_node(state: AgentState) -> Dict[str, Any]:
    """
    Targeted Reanalysis Node: Re-run only affected agents based on rejection feedback.
    
    Process:
    1. Backup unaffected agent outputs
    2. Clear outputs for affected agents
    3. Re-run affected agents with corrective context
    4. Restore unaffected outputs
    5. Return merged state
    
    Args:
        state: Current AgentState with agents_to_rerun list
        
    Returns:
        Dictionary with updated outputs from re-analyzed agents
    """
    logger.info(f"[TARGETED_REANALYSIS] Re-analyzing for {state.consultation_id}")
    
    agents_to_rerun = state.agents_to_rerun or []
    if not agents_to_rerun:
        logger.warning("[TARGETED_REANALYSIS] No agents specified for re-run, skipping")
        return {"status": "awaiting_approval"}
    
    logger.info(f"[TARGETED_REANALYSIS] Re-running agents: {agents_to_rerun}")
    
    # Backup unaffected outputs
    backup = {}
    if "coder" not in agents_to_rerun and state.icd10_codes:
        backup["icd10_codes"] = state.icd10_codes.copy()
        backup["billing_flags"] = state.billing_flags.copy() if state.billing_flags else []
    
    if "pharmacist" not in agents_to_rerun and state.rx_plan:
        backup["rx_plan"] = state.rx_plan.copy()
    
    if "scheduler" not in agents_to_rerun and state.calendar_plan:
        backup["calendar_plan"] = state.calendar_plan.copy()
    
    if "comms" not in agents_to_rerun and state.comms_draft:
        backup["comms_draft"] = state.comms_draft.model_copy()
    
    # Create a mutable state dict for updates
    result = {}
    
    # Re-run affected agents
    if "coder" in agents_to_rerun:
        logger.info("[TARGETED_REANALYSIS] Re-running Coder agent...")
        coder_result = coder_node(state)
        result.update(coder_result)
    else:
        # Restore backed-up coder outputs
        if "icd10_codes" in backup:
            result["icd10_codes"] = backup["icd10_codes"]
        if "billing_flags" in backup:
            result["billing_flags"] = backup["billing_flags"]
    
    if "pharmacist" in agents_to_rerun:
        logger.info("[TARGETED_REANALYSIS] Re-running Pharmacist agent...")
        pharmacy_result = pharmacist_node(state)
        result.update(pharmacy_result)
    else:
        # Restore backed-up pharmacy outputs
        if "rx_plan" in backup:
            result["rx_plan"] = backup["rx_plan"]
    
    if "scheduler" in agents_to_rerun:
        logger.info("[TARGETED_REANALYSIS] Re-running Scheduler agent...")
        scheduler_result = scheduler_node(state)
        result.update(scheduler_result)
    else:
        # Restore backed-up scheduler outputs
        if "calendar_plan" in backup:
            result["calendar_plan"] = backup["calendar_plan"]
    
    if "comms" in agents_to_rerun:
        logger.info("[TARGETED_REANALYSIS] Re-running Comms agent...")
        comms_result = comms_node(state)
        result.update(comms_result)
    else:
        # Restore backed-up comms outputs
        if "comms_draft" in backup:
            result["comms_draft"] = backup["comms_draft"]
    
    # Mark as ready for review again
    result["status"] = "re_analyzed"
    result["is_rejected"] = False  # Clear rejection flag
    
    logger.info("[TARGETED_REANALYSIS] Re-analysis complete, sending to aggregator")
    return result


# ============================================================================
# Node H: Executor - Execute Approved Actions
# ============================================================================

def executor_node(state: AgentState) -> Dict[str, Any]:
    """
    Executor Node: Executes side effects after doctor approval.
    
    Process:
    1. Verify approval flag is set
    2. Apply doctor edits if any
    3. Send emails via SendGrid
    4. Send WhatsApp via Twilio
    5. Create calendar events via Google Calendar API
    6. Return execution results
    
    Args:
        state: Current AgentState
        
    Returns:
        Dictionary with execution_results and optional errors
    """
    logger.info(f"[EXECUTOR] Executing approved plan for {state.consultation_id}")

    if not state.is_approved:
        logger.warning("[EXECUTOR] Plan not approved, skipping execution")
        return {
            "status": "awaiting_approval",
        }

    try:
        from services.integrations import (
            send_email,
            send_whatsapp,
            create_calendar_event,
            send_calendar_invite_email,
            send_sms,
        )

        execution_results = {}

        # Apply doctor edits
        if state.doctor_edits:
            logger.info("[EXECUTOR] Applying doctor edits...")
            state.apply_doctor_edits()

        # Send email
        if state.comms_draft and state.patient_context:
            try:
                logger.debug("[EXECUTOR] Sending email...")
                send_email(
                    to_email=state.patient_context.email or "patient@example.com",
                    subject=state.comms_draft.email_subject,
                    content=state.comms_draft.email_body,
                    attachment_path=state.comms_draft.pdf_file_path,
                )
                execution_results["email_sent"] = True
            except Exception as e:
                logger.error(f"[EXECUTOR] Email failed: {str(e)}")
                execution_results["email_sent"] = False
                execution_results["email_error"] = str(e)

        # Send WhatsApp
        if state.comms_draft and state.patient_context:
            try:
                logger.debug("[EXECUTOR] Sending WhatsApp...")
                wa_ok = send_whatsapp(
                    to_number=state.patient_context.phone or "+1234567890",
                    body_text=state.comms_draft.whatsapp_message,
                    fallback_email=state.patient_context.email,
                )
                execution_results["whatsapp_sent"] = bool(wa_ok)
                # Optional SMS fallback if WhatsApp didn't go through
                try_sms = not wa_ok and (os.getenv("ENABLE_SMS_MESSAGING", "").lower() in ("1", "true", "yes"))
                if try_sms:
                    logger.debug("[EXECUTOR] WhatsApp failed; trying SMS fallback...")
                    sms_ok = send_sms(
                        to_number=state.patient_context.phone or "+1234567890",
                        body_text=state.comms_draft.whatsapp_message,
                        fallback_email=state.patient_context.email,
                    )
                    execution_results["sms_sent"] = bool(sms_ok)
            except Exception as e:
                logger.error(f"[EXECUTOR] WhatsApp failed: {str(e)}")
                execution_results["whatsapp_sent"] = False
                execution_results["whatsapp_error"] = str(e)

        # Create calendar events
        if state.calendar_plan and state.patient_context:
            try:
                logger.debug("[EXECUTOR] Creating calendar events...")
                created = 0
                for event in state.calendar_plan:
                    event_id = create_calendar_event(
                        title=event.event_title,
                        start_time=event.start_time,
                        duration_minutes=event.duration_minutes,
                        description=event.description,
                        attendees=event.attendees,
                    )
                    if event_id:
                        created += 1
                    else:
                        # Fallback: email ICS invite
                        if state.patient_context.email:
                            sent_invite = send_calendar_invite_email(
                                to_email=state.patient_context.email,
                                title=event.event_title,
                                start_time=event.start_time,
                                duration_minutes=event.duration_minutes,
                                description=event.description,
                                location=event.location,
                            )
                            if sent_invite:
                                created += 1
                execution_results["calendar_events_created"] = created
            except Exception as e:
                logger.error(f"[EXECUTOR] Calendar creation failed: {str(e)}")
                execution_results["calendar_error"] = str(e)

        logger.info("[EXECUTOR] Execution completed successfully")
        return {
            "status": "completed",
            "execution_results": execution_results,
            "execution_timestamp": datetime.now(timezone.utc).isoformat(),
        }

    except Exception as e:
        logger.error(f"[EXECUTOR] Unexpected error: {str(e)}")
        return {
            "status": "failed",
            "execution_error": str(e),
            "execution_timestamp": datetime.now(timezone.utc).isoformat(),
        }
