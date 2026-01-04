"""UI Components and utilities for CareFlow Streamlit Playground."""
import streamlit as st
from typing import Dict, Any, List, Tuple
import json
import requests
from datetime import datetime


class ConsultationCard:
    """Render consultation summary cards with consistent styling"""
    
    @staticmethod
    def prescription_card(drug_name: str, dosage: str, frequency: str, duration: str, notes: str = ""):
        """Render a prescription card"""
        with st.container():
            col1, col2 = st.columns([3, 1])
            with col1:
                st.markdown(f"### 💊 {drug_name}")
                details = f"**Dosage:** {dosage} | **Frequency:** {frequency} | **Duration:** {duration}"
                st.markdown(details)
                if notes:
                    st.info(f"📝 {notes}")
            with col2:
                st.markdown("&nbsp;")  # Spacer
    
    @staticmethod
    def icd10_card(code: str, description: str, similarity: float):
        """Render an ICD-10 code card"""
        similarity_pct = f"{similarity:.1%}"
        if similarity > 0.8:
            color = "🟢"
        elif similarity > 0.6:
            color = "🟡"
        else:
            color = "🔴"
        st.markdown(f"**{color} {code}** - {description}")
        st.progress(similarity, text=f"Match: {similarity_pct}")
    
    @staticmethod
    def communication_card(platform: str, recipient: str, content: str, status: str = "pending"):
        """Render a communication card"""
        status_emoji = "✅" if status == "sent" else "⏳" if status == "pending" else "❌"
        st.info(f"{status_emoji} **{platform}** → {recipient}")
        with st.expander("View content"):
            st.markdown(content)
    
    @staticmethod
    def calendar_card(title: str, start_time: str, duration: int, description: str):
        """Render a calendar event card"""
        st.success(f"📅 **{title}**")
        col1, col2 = st.columns(2)
        col1.metric("Date", start_time[:10])
        col2.metric("Duration", f"{duration}m")
        st.caption(description)


class StatusIndicator:
    """Status indicators and progress tracking"""
    
    STATUS_EMOJI = {
        "ingested": "📥",
        "analyzing": "⚙️",
        "awaiting_approval": "👥",
        "executing": "🚀",
        "completed": "✅",
        "failed": "❌",
        "rejected": "🚫"
    }
    
    STATUS_COLOR = {
        "ingested": "blue",
        "analyzing": "blue",
        "awaiting_approval": "orange",
        "executing": "orange",
        "completed": "green",
        "failed": "red",
        "rejected": "red"
    }
    
    @staticmethod
    def render_status_badge(status: str):
        """Render status badge with emoji and color"""
        emoji = StatusIndicator.STATUS_EMOJI.get(status, "❓")
        color = StatusIndicator.STATUS_COLOR.get(status, "gray")
        
        status_text = status.replace("_", " ").title()
        st.metric("Status", f"{emoji} {status_text}")
    
    @staticmethod
    def render_timeline(current_stage: str):
        """Render workflow timeline"""
        stages = [
            ("📥", "Ingested"),
            ("⚙️", "Analyzing"),
            ("👥", "Review"),
            ("🚀", "Execute"),
            ("✅", "Complete")
        ]
        
        stage_map = {
            "ingested": 0,
            "analyzing": 1,
            "awaiting_approval": 2,
            "executing": 3,
            "completed": 4,
            "failed": 4,
            "rejected": 2
        }
        
        current_idx = stage_map.get(current_stage, 0)
        
        cols = st.columns(5)
        for i, (emoji, label) in enumerate(stages):
            with cols[i]:
                if i <= current_idx:
                    st.markdown(f"<h3 style='text-align: center; color: #10b981;'>{emoji}</h3>", unsafe_allow_html=True)
                else:
                    st.markdown(f"<h3 style='text-align: center; color: #ccc;'>{emoji}</h3>", unsafe_allow_html=True)
                st.caption(label)
        
        # Progress bar
        progress = (current_idx + 1) / 5
        st.progress(progress, text=f"{current_idx + 1}/5 stages complete")


class DataVisualization:
    """Enhanced data visualization components"""
    
    @staticmethod
    def render_prescription_summary(prescriptions: List[Dict[str, Any]]):
        """Render prescription summary table"""
        if not prescriptions:
            st.info("No prescriptions")
            return
        
        data = []
        for rx in prescriptions:
            data.append({
                "Drug": rx.get("drug_name"),
                "Dosage": rx.get("dosage"),
                "Frequency": rx.get("frequency").replace("_", " ").title(),
                "Duration": rx.get("duration"),
                "Notes": rx.get("notes", "—")
            })
        
        st.dataframe(data, use_container_width=True, hide_index=True)
    
    @staticmethod
    def render_icd10_summary(codes: List[Dict[str, Any]]):
        """Render ICD-10 codes summary"""
        if not codes:
            st.info("No diagnosis codes")
            return
        
        for code in codes:
            similarity = code.get("similarity_score", 0)
            color_status = "🟢" if similarity > 0.8 else "🟡" if similarity > 0.6 else "🔴"
            
            col1, col2, col3 = st.columns([1, 2, 1])
            with col1:
                st.markdown(f"### {color_status}")
            with col2:
                st.markdown(f"**{code.get('code')}**\n{code.get('description')}")
            with col3:
                st.metric("Match", f"{similarity:.1%}")


class ExecutionSummary:
    """Execution summary and metrics display"""
    
    @staticmethod
    def render_execution_metrics(execution_results: Dict[str, Any]):
        """Render execution metrics cards"""
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            status = "✅" if execution_results.get("email_sent") else "❌"
            st.metric("Email", status)
        
        with col2:
            status = "✅" if execution_results.get("whatsapp_sent") else "❌"
            st.metric("WhatsApp", status)
        
        with col3:
            calendar_count = execution_results.get("calendar_events_created", 0)
            st.metric("Calendar Events", calendar_count)
        
        with col4:
            sms_sent = execution_results.get("sms_sent", False)
            status = "✅" if sms_sent else "—"
            st.metric("SMS", status)
    
    @staticmethod
    def render_delivery_status(state_data: Dict[str, Any]):
        """Render delivery status details"""
        exec_results = state_data.get("execution_results", {})
        
        st.subheader("📬 Delivery Status")
        
        # Email status
        if exec_results.get("email_sent"):
            st.success("✅ **Email delivered** to " + state_data.get("patient_context", {}).get("email", "N/A"))
            st.caption(f"Status Code: 200")
        
        # WhatsApp status
        if exec_results.get("whatsapp_sent"):
            whatsapp_sid = exec_results.get("whatsapp_sent", "")
            st.success(f"✅ **WhatsApp delivered** (SID: {whatsapp_sid})")
        
        # Calendar status
        calendar_count = exec_results.get("calendar_events_created", 0)
        if calendar_count > 0:
            st.success(f"✅ **{calendar_count} calendar invitation(s) sent** (Status: 202 Accepted)")
            calendar_plan = state_data.get("calendar_plan", [])
            for event in calendar_plan:
                st.caption(f"📅 {event.get('event_title')} - {event.get('start_time')[:10]}")
        
        # SMS status
        if exec_results.get("sms_sent"):
            st.success(f"✅ **SMS sent** to {state_data.get('patient_context', {}).get('phone', 'N/A')}")


class FormBuilder:
    """Dynamic form building utilities"""
    
    @staticmethod
    def render_soap_input_form():
        """Render SOAP note input form"""
        col1, col2 = st.columns(2)
        
        with col1:
            subjective = st.text_area(
                "**S**ubjective",
                placeholder="Patient reports...",
                height=120
            )
        
        with col2:
            objective = st.text_area(
                "**O**bjective",
                placeholder="Physical exam findings...",
                height=120
            )
        
        assessment = st.text_area(
            "**A**ssessment",
            placeholder="Clinical impression and differential diagnosis...",
            height=100
        )
        
        plan = st.text_area(
            "**P**lan",
            placeholder="Treatment recommendations...",
            height=120
        )
        
        return {
            "subjective": subjective,
            "objective": objective,
            "assessment": assessment,
            "plan": plan
        }
    
    @staticmethod
    def validate_soap_form(soap_data: Dict[str, str]) -> tuple[bool, str]:
        """Validate SOAP form data"""
        required_fields = ["subjective", "objective", "assessment", "plan"]
        
        for field in required_fields:
            if not soap_data.get(field, "").strip():
                return False, f"Missing required field: {field.title()}"
        
        return True, "Form valid"


class ExportUtilities:
    """Data export and reporting utilities"""
    
    @staticmethod
    def generate_json_report(state_data: Dict[str, Any]) -> str:
        """Generate JSON report"""
        return json.dumps(state_data, indent=2, default=str)
    
    @staticmethod
    def generate_text_report(state_data: Dict[str, Any]) -> str:
        """Generate plain text report"""
        report = []
        report.append("=" * 80)
        report.append("CAREFLOW CONSULTATION REPORT")
        report.append("=" * 80)
        report.append("")
        
        # Header
        report.append(f"Consultation ID: {state_data.get('consultation_id')}")
        report.append(f"Thread ID: {state_data.get('thread_id')}")
        report.append(f"Status: {state_data.get('status')}")
        report.append("")
        
        # Patient Info
        patient = state_data.get("patient_context", {})
        report.append("PATIENT INFORMATION")
        report.append("-" * 40)
        report.append(f"Name: {patient.get('full_name')}")
        report.append(f"Email: {patient.get('email')}")
        report.append(f"Phone: {patient.get('phone')}")
        report.append("")
        
        # Prescriptions
        report.append("PRESCRIPTIONS")
        report.append("-" * 40)
        for i, rx in enumerate(state_data.get("rx_plan", []), 1):
            report.append(f"{i}. {rx.get('drug_name')}")
            report.append(f"   Dosage: {rx.get('dosage')}")
            report.append(f"   Frequency: {rx.get('frequency')}")
            report.append(f"   Duration: {rx.get('duration')}")
            if rx.get('notes'):
                report.append(f"   Notes: {rx.get('notes')}")
        report.append("")
        
        # ICD-10 Codes
        report.append("DIAGNOSIS CODES")
        report.append("-" * 40)
        for code in state_data.get("icd10_codes", []):
            report.append(f"{code.get('code')} - {code.get('description')}")
        report.append("")
        
        # Calendar Events
        report.append("SCHEDULED APPOINTMENTS")
        report.append("-" * 40)
        for event in state_data.get("calendar_plan", []):
            report.append(f"- {event.get('event_title')}")
            report.append(f"  When: {event.get('start_time')}")
            report.append(f"  Duration: {event.get('duration_minutes')} minutes")
        report.append("")
        
        report.append("=" * 80)
        report.append(f"Generated: {datetime.now().isoformat()}")
        report.append("=" * 80)
        
        return "\n".join(report)


class APIClient:
    """Centralized API client with caching and error handling"""
    
    @staticmethod
    @st.cache_data(ttl=5)  # Cache for 5 seconds
    def fetch_state(thread_id: str, api_url: str):
        """Fetch workflow state with caching"""
        import requests
        try:
            response = requests.get(
                f"{api_url}/api/v1/state/{thread_id}",
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            st.error(f"Failed to fetch state: {str(e)}")
            return None
    
    @staticmethod
    def submit_consultation(payload: Dict[str, Any], api_url: str) -> bool:
        """Submit consultation with error handling"""
        import requests
        try:
            response = requests.post(
                f"{api_url}/api/v1/analyze",
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            return True
        except requests.exceptions.ConnectionError:
            st.error("❌ Cannot connect to API server")
            return False
        except requests.exceptions.HTTPError as e:
            st.error(f"❌ API Error: {e.response.status_code}")
            return False
    
    @staticmethod
    def execute_workflow(thread_id: str, payload: Dict[str, Any], api_url: str) -> bool:
        """Execute workflow with error handling"""
        import requests
        try:
            response = requests.post(
                f"{api_url}/api/v1/execute/{thread_id}",
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            return True
        except Exception as e:
            st.error(f"❌ Execution failed: {str(e)}")
            return False


# ============================================================================
# Demo/Sample Data Generators
# ============================================================================

def get_sample_consultation():
    """Get sample consultation data"""
    return {
        "patient_name": "Jane Doe",
        "patient_email": "jane.doe@example.com",
        "patient_phone": "+1-555-123-4567",
        "subjective": "Patient is a 45-year-old female presenting with complaints of persistent left knee pain for the past 3 weeks. Pain is described as sharp and stabbing, worse with walking and climbing stairs. Denies recent trauma or falls. No previous history of knee problems.",
        "objective": "Vital Signs: BP 120/80 mmHg, HR 78 bpm, Temperature 98.6°F. Physical Exam: Left knee shows mild swelling and erythema. Palpation reveals tenderness over the medial joint line. Lachman test is negative. McMurray test is positive, suggesting possible meniscal involvement. Range of motion is limited to 90 degrees of flexion.",
        "assessment": "Left knee pain with positive McMurray test and limited ROM suggests acute meniscal tear or ligament sprain. Differential diagnosis includes patellofemoral pain syndrome and early osteoarthritis. No signs of infection or systemic inflammation.",
        "plan": "1. Ibuprofen 400mg three times daily for 7 days for pain management\n2. Apply ice therapy 15 minutes every 2-3 hours for inflammation\n3. Rest and elevation of the affected limb\n4. Referral to orthopedic physiotherapy\n5. Follow-up appointment in 2 weeks to assess progress\n6. Consider MRI if symptoms do not improve"
    }
