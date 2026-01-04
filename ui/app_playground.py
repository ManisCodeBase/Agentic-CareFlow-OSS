"""
CareFlow Agentic Orchestrator - Streamlit Playground UI

Modern, intuitive UI for the complete consultation workflow:
- Analyze: Submit consultation SOAP notes
- Poll: Monitor workflow progress in real-time
- Execute: Review and approve recommendations
- Results: View generated prescriptions, communications, and calendar invites
"""

import streamlit as st
import requests
import json
import time
from datetime import datetime
from typing import Optional, Dict, Any
import uuid

# ============================================================================
# Page Configuration & Styling
# ============================================================================

st.set_page_config(
    page_title="CareFlow Orchestrator",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "Get Help": "https://github.com",
        "Report a bug": "https://github.com",
        "About": "CareFlow Agentic Healthcare Orchestrator v1.0"
    }
)

# Clean, minimal CSS styling
st.markdown("""
<style>
    /* Typography - Balanced sizing */
    h1 {
        font-size: 2.2rem;
        font-weight: 700;
        margin-bottom: 1rem;
    }
    
    h2 {
        font-size: 1.6rem;
        font-weight: 600;
        margin-bottom: 0.8rem;
    }
    
    h3 {
        font-size: 1.2rem;
        font-weight: 600;
        margin-bottom: 0.6rem;
    }
    
    /* Tabs styling - NO sticky positioning */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    
    .stTabs [role="tab"] {
        font-size: 16px;
        font-weight: 600;
        padding: 10px 20px;
        border-radius: 5px 5px 0 0;
    }
    
    .stTabs [aria-selected="true"] {
        background-color: #667eea;
        color: white;
    }
    
    /* Metric styling */
    [data-testid="stMetricValue"] {
        font-size: 1.8rem;
        font-weight: 600;
    }
    
    [data-testid="stMetricLabel"] {
        font-size: 0.95rem;
        font-weight: 500;
        color: #666;
    }
    
    /* Button styling */
    .stButton button {
        font-weight: 500;
    }
    
    /* Code blocks */
    .stCode {
        background-color: #f5f5f5;
        border-radius: 6px;
    }
</style>
""", unsafe_allow_html=True)

# ============================================================================
# Session State Management
# ============================================================================

if "consultation_id" not in st.session_state:
    st.session_state.consultation_id = None
if "thread_id" not in st.session_state:
    st.session_state.thread_id = None
if "workflow_status" not in st.session_state:
    st.session_state.workflow_status = None
if "state_data" not in st.session_state:
    st.session_state.state_data = None
if "api_url" not in st.session_state:
    # Use environment variable if running in Docker, otherwise default to localhost
    import os
    st.session_state.api_url = os.getenv("API_URL", "http://127.0.0.1:9000")
if "doctor_id" not in st.session_state:
    st.session_state.doctor_id = "doc_" + str(uuid.uuid4())[:8]
if "show_rejection_form" not in st.session_state:
    st.session_state.show_rejection_form = False
if "show_reanalysis_banner" not in st.session_state:
    st.session_state.show_reanalysis_banner = False
if "last_revision" not in st.session_state:
    st.session_state.last_revision = 0
if "pre_rejection_plan" not in st.session_state:
    st.session_state.pre_rejection_plan = None
if "auto_poll_monitor" not in st.session_state:
    st.session_state.auto_poll_monitor = True

# ============================================================================
# Configuration & API Helpers
# ============================================================================

@st.cache_resource
def get_api_base():
    """Get API base URL from session state"""
    return st.session_state.api_url

def make_request(method: str, endpoint: str, **kwargs) -> Optional[Dict[str, Any]]:
    """Make HTTP request with error handling"""
    try:
        url = f"{get_api_base()}/api/v1/{endpoint}"
        response = requests.request(method, url, timeout=30, **kwargs)
        response.raise_for_status()
        return response.json() if response.text else {}
    except requests.exceptions.ConnectionError:
        st.error("❌ Cannot connect to API. Is the server running?")
        return None
    except requests.exceptions.HTTPError as e:
        st.error(f"❌ API Error: {e.response.status_code} - {e.response.text}")
        return None
    except Exception as e:
        st.error(f"❌ Error: {str(e)}")
        return None

# ============================================================================
# Sidebar Configuration
# ============================================================================

with st.sidebar:
    st.title("⚙️ Configuration")
    
    # API Configuration
    with st.expander("🔌 API Settings", expanded=False):
        api_url = st.text_input(
            "API Base URL",
            value=st.session_state.api_url,
            placeholder="http://127.0.0.1:9000"
        )
        if api_url != st.session_state.api_url:
            st.session_state.api_url = api_url
        
        # Test connection
        if st.button("🧪 Test Connection", use_container_width=True):
            try:
                response = requests.get(f"{st.session_state.api_url}/health", timeout=5)
                if response.status_code == 200:
                    st.success("✅ Connected to API!")
                else:
                    st.error(f"❌ API Error: {response.status_code}")
            except requests.exceptions.ConnectionError:
                st.error("❌ Cannot connect to API. Is the server running?")
            except Exception as e:
                st.error(f"❌ Error: {str(e)}")
    
    st.divider()
    
    # Current Session Info
    st.subheader("📋 Current Session")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Thread ID", st.session_state.thread_id or "None")
    with col2:
        st.metric("Status", st.session_state.workflow_status or "Idle")
    
    if st.session_state.thread_id:
        if st.button("🔄 Clear Session", use_container_width=True):
            st.session_state.consultation_id = None
            st.session_state.thread_id = None
            st.session_state.workflow_status = None
            st.session_state.state_data = None
            st.rerun()

# ============================================================================
# Main Navigation Tabs
# ============================================================================

tab1, tab2, tab3, tab4 = st.tabs([
    "📝 Analyze",
    "📊 Monitor", 
    "✅ Approve & Execute",
    "📈 Results"
])

# ============================================================================
# TAB 1: Analyze - Submit Consultation
# ============================================================================

with tab1:
    st.header("📝 Consultation Analysis", divider="rainbow")
    st.markdown("**Submit a new SOAP note for agentic analysis and recommendation generation.**", help="The AI agents will analyze the clinical notes and generate evidence-based recommendations.")
    
    col_left, col_right = st.columns([2, 1])
    
    with col_left:
        with st.container():
            st.subheader("👤 Patient Information", divider="blue")
            
            col1, col2, col3 = st.columns(3)
            with col1:
                patient_names = ["Jane Doe", "John Smith", "Emily Johnson", "Robert Williams"]
                patient_name = st.selectbox("Full Name", patient_names, placeholder="Select patient or enter new")
            with col2:
                patient_emails = ["manisshoping@gmail.com", "jane.doe@example.com", "john.smith@example.com", "emily.johnson@example.com", "robert.williams@example.com"]
                patient_email = st.selectbox("Email", patient_emails, placeholder="Select email")
            with col3:
                patient_phone = st.text_input("Phone", value="+917093964645", disabled=True)
                st.caption("Fixed to linked WhatsApp number as part of testing")
            
            patient_id = str(uuid.uuid4())[:8]
            doctor_id = st.selectbox(
                "Consulting Physician",
                ["DR_001 - Dr. Smith", "DR_002 - Dr. Johnson", "DR_003 - Dr. Williams"],
                format_func=lambda x: x.split(" - ")[1]
            )
            doctor_id = doctor_id.split(" - ")[0]
    
    with col_right:
        st.info(
            f"""
            **Session Information**
            - Patient ID: `{patient_id}`
            - Doctor ID: `{doctor_id}`
            - Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            """
        )
    
    st.divider()
    
    # SOAP Note Input
    st.subheader("📄 SOAP Note Entry", divider="blue")
    
    # Example data buttons
    example_col1, example_col2, example_col3, example_spacer = st.columns([1, 1, 1, 2])
    
    with example_col1:
        if st.button("📋 Example 1: Bronchitis", use_container_width=True):
            st.session_state.example_1_loaded = True
            st.session_state.example_2_loaded = False
            st.session_state.example_3_loaded = False
    
    with example_col2:
        if st.button("📋 Example 2: Diabetes", use_container_width=True):
            st.session_state.example_1_loaded = False
            st.session_state.example_2_loaded = True
            st.session_state.example_3_loaded = False
    
    with example_col3:
        if st.button("📋 Example 3: Angina", use_container_width=True):
            st.session_state.example_1_loaded = False
            st.session_state.example_2_loaded = False
            st.session_state.example_3_loaded = True
    
    with example_spacer:
        if st.button("🗑️ Clear", use_container_width=True, help="Clear all examples and start fresh"):
            st.session_state.example_1_loaded = False
            st.session_state.example_2_loaded = False
            st.session_state.example_3_loaded = False
            st.rerun()
    
    # Initialize example data states
    if "example_1_loaded" not in st.session_state:
        st.session_state.example_1_loaded = False
    if "example_2_loaded" not in st.session_state:
        st.session_state.example_2_loaded = False
    if "example_3_loaded" not in st.session_state:
        st.session_state.example_3_loaded = False
    
    # Load example data based on button clicks
    example_data = {
        "subjective": "",
        "objective": "",
        "assessment": "",
        "plan": ""
    }
    
    if st.session_state.example_1_loaded:
        example_data = {
            "subjective": "Patient is a 45-year-old female presenting with a chief complaint of persistent cough for the past 2 weeks. Patient reports productive cough with yellow-green sputum, mild shortness of breath on exertion, and chest tightness. Denies fever, chills, or night sweats. No history of smoking.",
            "objective": "Vitals: BP 128/82, HR 78, RR 18, Temp 98.4°F, SpO2 97% on room air\nGeneral: Alert and oriented, mild respiratory distress\nRespiratory: Bilateral lung sounds clear, no wheezing, mild scattered rhonchi\nCardiovascular: Regular rate and rhythm, no murmurs",
            "assessment": "1. Acute bronchitis, unspecified\n2. Productive cough\n3. Mild dyspnea",
            "plan": "1. Prescribe guaifenesin 400mg BID for 10 days\n2. Recommend increased fluid intake\n3. Advise rest and avoid irritants\n4. Follow-up in 1 week if symptoms persist\n5. Return immediately if develops fever or worsening shortness of breath"
        }
        st.success("✅ Example 1 loaded: Acute Bronchitis")
    
    elif st.session_state.example_2_loaded:
        example_data = {
            "subjective": "62-year-old male with established Type 2 Diabetes Mellitus presents for routine follow-up. Reports good adherence to metformin. Recent home glucose readings averaging 130-150 mg/dL fasting. Denies polyuria, polydipsia, or polyphagia. No numbness or tingling in feet.",
            "objective": "Vitals: BP 142/88, HR 72, BMI 31.2\nLabs: HbA1c 7.2%, fasting glucose 145 mg/dL, Creatinine 1.1\nFoot exam: No ulcers, pulses intact bilaterally, monofilament sensation normal",
            "assessment": "1. Type 2 Diabetes Mellitus, controlled\n2. Hypertension, stage 1\n3. Obesity",
            "plan": "1. Continue metformin 1000mg BID\n2. Start lisinopril 10mg daily for blood pressure\n3. Dietary counseling and weight management referral\n4. Order retinal exam\n5. Repeat HbA1c in 3 months"
        }
        st.success("✅ Example 2 loaded: Type 2 Diabetes Management")
    
    elif st.session_state.example_3_loaded:
        example_data = {
            "subjective": "68-year-old male presents with chest pain. Describes substernal pressure-like sensation, 6/10 severity, occurring with exertion, relieved by rest. Duration 5-10 minutes per episode. Episodes increasing in frequency over past month. Denies radiation to arm or jaw. History of hypertension and hyperlipidemia.",
            "objective": "Vitals: BP 156/92, HR 88, RR 16, Temp 98.6°F\nCardiovascular: Regular rhythm, S4 gallop present, no murmurs\nRespiratory: Clear to auscultation bilaterally\nEKG: Sinus rhythm, no acute ST changes",
            "assessment": "1. Angina pectoris, unstable\n2. Hypertensive heart disease\n3. Rule out acute coronary syndrome",
            "plan": "1. Order troponin levels, CK-MB\n2. Schedule stress test\n3. Start aspirin 81mg daily\n4. Nitroglycerin SL PRN for chest pain\n5. Cardiology consultation\n6. Admit for observation if troponin elevated"
        }
        st.success("✅ Example 3 loaded: Angina Pectoris")
    
    st.divider()
    
    soap_col1, soap_col2 = st.columns(2)
    
    with soap_col1:
        subjective = st.text_area(
            "**S**ubjective",
            value=example_data["subjective"],
            placeholder="Patient reports persistent left knee pain for 3 weeks, difficulty walking...",
            height=150
        )
    
    with soap_col2:
        objective = st.text_area(
            "**O**bjective",
            value=example_data["objective"],
            placeholder="BP 120/80, HR 78. Left knee exam shows mild swelling and tenderness...",
            height=150
        )
    
    assessment = st.text_area(
        "**A**ssessment",
        value=example_data["assessment"],
        placeholder="Acute pain in left knee, likely ligament sprain or meniscal tear. Differential includes...",
        height=150
    )
    
    plan = st.text_area(
        "**P**lan",
        value=example_data["plan"],
        placeholder="1. NSAIDs (Ibuprofen 400mg 3x daily) for 7 days\n2. Ice therapy, elevation, rest\n3. Physiotherapy referral\n4. Follow-up in 2 weeks",
        height=150
    )
    
    st.divider()
    
    # Submit Button
    st.divider()
    
    # Only show submit button if not currently processing
    if st.session_state.workflow_status not in ["analyzing", "awaiting_approval"]:
        if st.button("🚀 Submit Consultation", use_container_width=True, type="primary", key="submit_consultation"):
            if not all([patient_name, patient_email, subjective, objective, assessment, plan]):
                st.error("❌ Please fill in all required fields")
            else:
                # Clear example flags to prevent state contamination
                st.session_state.example_1_loaded = False
                st.session_state.example_2_loaded = False
                st.session_state.example_3_loaded = False
                
                with st.spinner("📤 Submitting consultation..."):
                    payload = {
                        "consultation_id": str(uuid.uuid4()),
                        "patient_id": patient_id,
                        "doctor_id": doctor_id,
                        "soap_note": {
                            "subjective": subjective,
                            "objective": objective,
                            "assessment": assessment,
                            "plan": plan
                        },
                        "patient_context": {
                            "patient_id": patient_id,
                            "full_name": patient_name,
                            "email": patient_email,
                            "phone": patient_phone,
                        }
                    }
                    
                    result = make_request("POST", "analyze", json=payload)
                    
                    if result:
                        st.session_state.consultation_id = payload["consultation_id"]
                        st.session_state.thread_id = payload["consultation_id"]
                        st.session_state.workflow_status = "analyzing"
                        
                        st.success("✅ Consultation submitted successfully!")
                        st.info(f"Thread ID: `{st.session_state.thread_id}`")
                        st.info("📊 Switch to the **Monitor** tab to track real-time progress.")
                        time.sleep(2)
                        st.rerun()
    else:
        st.info(f"⏳ Consultation in progress (Status: {st.session_state.workflow_status}). Go to Monitor or Approve tabs.")
        if st.button("🔄 Start New Consultation", use_container_width=True):
            st.session_state.consultation_id = None
            st.session_state.thread_id = None
            st.session_state.workflow_status = None
            st.rerun()
    
   

# ============================================================================
# TAB 2: Monitor - Real-time Status & Results
# ============================================================================

with tab2:
    st.header("📊 Workflow Monitor", divider="rainbow")
    st.markdown("**Real-time monitoring of consultation processing across parallel agents.**", help="Watch as multiple AI agents analyze the case simultaneously and generate recommendations.")
    
    if not st.session_state.thread_id:
        st.warning("⚠️ **No Active Consultation**")
        st.info("Please submit a consultation in the **Analyze** tab to get started.")
    else:
        # Auto-refresh control
        col_refresh, col_auto, col_interval = st.columns([1, 1, 1])
        with col_refresh:
            if st.button("🔄 Refresh Now", use_container_width=True):
                st.session_state.state_data = None
                st.rerun()
        
        with col_auto:
            auto_poll = st.checkbox(
                "Auto-poll", 
                value=st.session_state.auto_poll_monitor,
                help="Automatically refresh until awaiting approval"
            )
            if auto_poll != st.session_state.auto_poll_monitor:
                st.session_state.auto_poll_monitor = auto_poll
        
        with col_interval:
            poll_interval = st.selectbox(
                "Interval",
                options=[2, 3, 5, 10],
                index=1,
                help="Polling interval in seconds"
            )
        
        # Fetch current state
        with st.spinner("⏳ Fetching workflow status..."):
            state_result = make_request("GET", f"state/{st.session_state.thread_id}")
        
        if state_result:
            st.session_state.state_data = state_result
            status = state_result.get("status", "unknown")
            revision_count = state_result.get("revision_count", 0)
            
            # Status Indicator with Timeline
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                status_color = {
                    "ingested": "🟡",
                    "awaiting_approval": "🟠",
                    "completed": "🟢",
                    "failed": "🔴",
                    "rejected": "🔴",
                    "re_analyzing": "🔵",
                    "escalated": "🔴"
                }.get(status, "⚪")
                st.metric("Current Status", f"{status_color} {status.replace('_', ' ').title()}")
            
            with col2:
                created = state_result.get("created_at", "")
                if created:
                    created_dt = datetime.fromisoformat(created.replace('Z', '+00:00'))
                    elapsed = datetime.now(created_dt.tzinfo) - created_dt
                    st.metric("Time Elapsed", f"{int(elapsed.total_seconds())}s")
                else:
                    st.metric("Time Elapsed", "—")
            
            with col3:
                st.metric("Thread ID", st.session_state.thread_id[:8] + "...")
            
            with col4:
                if revision_count > 0:
                    st.metric("Revisions", f"✏️ {revision_count}")
                else:
                    st.metric("Revisions", "0")
            
            st.divider()
            
            # Show revision history if present
            revision_history = state_result.get("revision_history", [])
            if revision_history:
                with st.expander(f"📜 Revision History ({len(revision_history)} revision(s))", expanded=False):
                    for i, revision in enumerate(revision_history, 1):
                        timestamp = revision.get('timestamp', 'Unknown')
                        if timestamp != 'Unknown':
                            try:
                                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                                timestamp = dt.strftime('%Y-%m-%d %H:%M:%S')
                            except (ValueError, AttributeError):
                                pass
                        
                        st.markdown(f"""
                        **Revision #{i}** - {timestamp}
                        - **Category:** {revision.get('feedback_category', 'N/A').replace('_', ' ').title()}
                        - **Severity:** {revision.get('severity', 'N/A').upper()}
                        - **Affected Components:** {', '.join(revision.get('affected_components', []))}
                        - **Clinical Rationale:** {revision.get('clinical_rationale', 'N/A')}
                        - **Physician:** {revision.get('rejecting_physician', 'N/A')}
                        """)
                        if i < len(revision_history):
                            st.divider()
            
            # Workflow Results by Component
            st.subheader("🔍 Analysis Results by Component", divider="blue")
            
            # Extract drafts from nested structure
            drafts = state_result.get("drafts", {})
            rx_plan = drafts.get("rx_plan", [])
            comms_draft = drafts.get("comms")
            calendar_plan = drafts.get("calendar", [])
            icd10_codes = state_result.get("icd10_codes", [])
            
            # Create expandable sections for each agent's output
            result_cols = st.columns(2)
            
            with result_cols[0]:
                with st.expander("💊 Pharmacist - Prescriptions", expanded=True):
                    if rx_plan:
                        for i, rx in enumerate(rx_plan, 1):
                            st.info(f"**Rx {i}: {rx.get('drug_name')}**")
                            cols = st.columns(4)
                            cols[0].metric("Dosage", rx.get('dosage', 'N/A'))
                            cols[1].metric("Frequency", rx.get('frequency', 'N/A').replace('_', ' ').title())
                            cols[2].metric("Duration", rx.get('duration', 'N/A'))
                            if rx.get('notes'):
                                st.caption(f"📝 {rx.get('notes')}")
                    else:
                        st.caption("No prescriptions generated yet")
                
                with st.expander("🏥 Coder - Diagnosis Codes"):
                    if icd10_codes:
                        for i, code in enumerate(icd10_codes, 1):
                            st.success(f"**{code.get('code')}** - {code.get('description')}")
                            st.caption(f"Similarity: {code.get('similarity_score', 0):.2%}")
                    else:
                        st.caption("No ICD-10 codes retrieved yet")
            
            with result_cols[1]:
                with st.expander("📧 Communications - Drafts", expanded=True):
                    if comms_draft:
                        st.markdown(f"**Subject:** {comms_draft.get('email_subject')}")
                        with st.expander("📨 Email Body"):
                            st.markdown(comms_draft.get('email_body', ''))
                        with st.expander("💬 WhatsApp Message"):
                            st.info(comms_draft.get('whatsapp_message', ''))
                    else:
                        st.caption("No communications drafted yet")
                
                with st.expander("📅 Scheduler - Calendar Events"):
                    if calendar_plan:
                        for i, event in enumerate(calendar_plan, 1):
                            st.info(f"**{i}. {event.get('event_title')}**")
                            cols = st.columns(2)
                            cols[0].metric("Start Time", event.get('start_time', 'TBD')[:10])
                            cols[1].metric("Duration", f"{event.get('duration_minutes')}m")
                            st.caption(event.get('description', ''))
                    else:
                        st.caption("No calendar events scheduled yet")
            
            # Auto-polling logic - stops when awaiting approval, completed, failed, or escalated
            should_poll = auto_poll and status not in ["awaiting_approval", "completed", "failed", "escalated", "max_retries_exceeded"]
            
            if should_poll:
                st.info(f"⏱️ Auto-polling active... Next refresh in {poll_interval} seconds. Status: **{status}**")
                time.sleep(poll_interval)
                st.rerun()
            elif auto_poll and status == "awaiting_approval":
                st.success("✅ Workflow ready for review! Auto-polling stopped.")
                # Disable auto-poll once awaiting approval
                st.session_state.auto_poll_monitor = False

# ============================================================================
# TAB 3: Approve & Execute
# ============================================================================

with tab3:
    st.header("✅ Approval & Execution", divider="rainbow")
    st.markdown("**Review recommendations and approve for execution.**", help="Make edits to prescriptions, communications, and calendar events before final approval.")
    
    # Show reanalysis banner if present
    if st.session_state.get("show_reanalysis_banner"):
        col_banner, col_ack = st.columns([4, 1])
        with col_banner:
            st.success(f"""
            🆕 **Plan Updated - Revision #{st.session_state.get('last_revision', '?')}**
            
            The AI has re-analyzed based on your feedback. Please review the updated recommendations below.
            Changed components are highlighted with 🆕 markers.
            """)
        with col_ack:
            if st.button("✓ Acknowledged", use_container_width=True):
                st.session_state.show_reanalysis_banner = False
                st.rerun()
    
    if not st.session_state.thread_id:
        st.warning("⚠️ **No Active Consultation**")
        st.info("Please submit a consultation in the **Analyze** tab to get started.")
    else:
        # Fetch current state
        state_result = make_request("GET", f"state/{st.session_state.thread_id}")
        
        if not state_result:
            st.error("❌ Could not fetch workflow state")
        else:
            status = state_result.get("status", "unknown")
            
            # Status check
            if status == "completed":
                st.success("✅ This consultation has already been executed.")
                st.info("View results in the **Results** tab.")
            elif status != "awaiting_approval":
                st.info(f"⏳ Workflow is currently in **{status}** status. Please wait for approval stage.")
                
                # Show progress
                progress_stages = ["ingested", "analyzing", "awaiting_approval", "completed"]
                current_idx = progress_stages.index(status) if status in progress_stages else 0
                st.progress(current_idx / len(progress_stages), text=f"Progress: {status.replace('_', ' ').title()}")
            else:
                # Show approval review interface
                st.subheader("📋 Full Plan Review & Edit", divider="orange")
                
                # Add refresh button to explicitly refresh data
                col_refresh, col_info = st.columns([1, 4])
                with col_refresh:
                    if st.button("🔄 Refresh", use_container_width=True, help="Click to refresh data from server"):
                        st.cache_data.clear()
                        st.rerun()
                with col_info:
                    st.markdown("**Review all generated recommendations below. Make edits directly and then approve or reject the plan.**")
                
                # Force refresh - clear any cached state data
                if "last_fetched_thread" not in st.session_state or st.session_state.last_fetched_thread != st.session_state.thread_id:
                    st.session_state.last_fetched_thread = st.session_state.thread_id
                    st.cache_data.clear()
                
                # Extract drafts from nested structure - always get fresh data
                drafts = state_result.get("drafts", {})
                rx_plan = drafts.get("rx_plan", [])
                comms_draft = drafts.get("comms")
                calendar_plan = drafts.get("calendar", [])
                icd10_codes = state_result.get("icd10_codes", [])
                
# Show revision summary if plan has been revised
                revision_count = state_result.get("revision_count", 0)
                if revision_count > 0:
                    st.info(f"🔄 **This plan has been revised {revision_count} time(s).** Review the changes below.")
                
                # Initialize session state for edits
                if "rx_edits" not in st.session_state:
                    st.session_state.rx_edits = {}
                if "calendar_edits" not in st.session_state:
                    st.session_state.calendar_edits = {}
                if "comms_edits" not in st.session_state:
                    # Initialize with actual values from comms_draft if available
                    if comms_draft:
                        st.session_state.comms_edits = {
                            "email_subject": comms_draft.get("email_subject", ""),
                            "email_body": comms_draft.get("email_body", ""),
                            "whatsapp_message": comms_draft.get("whatsapp_message", "")
                        }
                    else:
                        st.session_state.comms_edits = {"email_subject": "", "email_body": "", "whatsapp_message": ""}
                
                # Doctor Notes (for audit trail)
                doctor_notes = st.text_area(
                    "📝 Doctor's Review Notes (Optional)",
                    placeholder="Document why you approved or what changes you made...",
                    height=80,
                    help="These notes will be logged for audit purposes"
                )
                
                st.divider()
                
                # Show before/after comparison if plan was revised
                if st.session_state.get("pre_rejection_plan") and revision_count > 0:
                    with st.expander("🔍 Compare Before/After Revision", expanded=False):
                        st.markdown("**See what changed after your rejection feedback:**")
                        
                        # Compare prescriptions
                        old_rx = st.session_state.pre_rejection_plan.get("rx_plan", [])
                        if old_rx or rx_plan:
                            st.subheader("💊 Prescriptions Comparison")
                            col_before, col_after = st.columns(2)
                            
                            with col_before:
                                st.markdown("**❌ Before Rejection**")
                                if old_rx:
                                    for rx in old_rx:
                                        drug = rx.get('drug_name', 'Unknown')
                                        dosage = rx.get('dosage', 'N/A')
                                        st.caption(f"• {drug} - {dosage}")
                                else:
                                    st.caption("No prescriptions")
                            
                            with col_after:
                                st.markdown("**✅ After Re-analysis**")
                                if rx_plan:
                                    for rx in rx_plan:
                                        drug = rx.get('drug_name', 'Unknown')
                                        dosage = rx.get('dosage', 'N/A')
                                        # Check if this is new or modified
                                        is_new = not any(old.get('drug_name') == drug and old.get('dosage') == dosage for old in old_rx)
                                        if is_new:
                                            st.success(f"🆕 {drug} - {dosage}")
                                        else:
                                            st.caption(f"• {drug} - {dosage}")
                                else:
                                    st.caption("No prescriptions")
                        
                        # Compare calendar events
                        old_cal = st.session_state.pre_rejection_plan.get("calendar_plan", [])
                        if old_cal or calendar_plan:
                            st.divider()
                            st.subheader("📅 Calendar Events Comparison")
                            col_before2, col_after2 = st.columns(2)
                            
                            with col_before2:
                                st.markdown("**❌ Before Rejection**")
                                if old_cal:
                                    for event in old_cal:
                                        title = event.get('event_title', 'Unknown')
                                        st.caption(f"• {title}")
                                else:
                                    st.caption("No events")
                            
                            with col_after2:
                                st.markdown("**✅ After Re-analysis**")
                                if calendar_plan:
                                    for event in calendar_plan:
                                        title = event.get('event_title', 'Unknown')
                                        is_new = not any(old.get('event_title') == title for old in old_cal)
                                        if is_new:
                                            st.success(f"🆕 {title}")
                                        else:
                                            st.caption(f"• {title}")
                                else:
                                    st.caption("No events")
                
                # PRESCRIPTIONS - Fully Editable
                st.subheader("💊 Prescriptions (Editable)", divider="green")
                if rx_plan:
                    for idx, rx in enumerate(rx_plan):
                        with st.expander(f"Rx {idx + 1}: {rx.get('drug_name')}", expanded=True):
                            col_rx1, col_rx2 = st.columns(2)
                            
                            with col_rx1:
                                st.session_state.rx_edits[idx] = {
                                    "drug_name": st.text_input(
                                        f"Drug Name [{idx}]",
                                        value=st.session_state.rx_edits.get(idx, {}).get("drug_name", rx.get('drug_name')),
                                        key=f"rx_drug_{idx}"
                                    ),
                                    "dosage": st.text_input(
                                        f"Dosage [{idx}]",
                                        value=st.session_state.rx_edits.get(idx, {}).get("dosage", rx.get('dosage')),
                                        key=f"rx_dosage_{idx}"
                                    ),
                                }
                            
                            with col_rx2:
                                freq_options = ["once_daily", "twice_daily", "three_times_daily", "four_times_daily", "every_6_hours", "every_8_hours", "every_12_hours", "as_needed"]
                                current_freq = rx.get('frequency', 'twice_daily')
                                if current_freq not in freq_options:
                                    current_freq = 'twice_daily'
                                
                                st.session_state.rx_edits[idx]["frequency"] = st.selectbox(
                                    f"Frequency [{idx}]",
                                    freq_options,
                                    index=freq_options.index(current_freq),
                                    key=f"rx_freq_{idx}"
                                )
                                st.session_state.rx_edits[idx]["duration"] = st.text_input(
                                    f"Duration [{idx}]",
                                    value=st.session_state.rx_edits.get(idx, {}).get("duration", rx.get('duration')),
                                    key=f"rx_duration_{idx}"
                                )
                            
                            st.session_state.rx_edits[idx]["notes"] = st.text_area(
                                f"Notes/Warnings [{idx}]",
                                value=st.session_state.rx_edits.get(idx, {}).get("notes", rx.get('notes', '')),
                                height=60,
                                key=f"rx_notes_{idx}",
                                help="Allergies, contraindications, special instructions"
                            )
                else:
                    st.info("✅ No prescriptions - patient may not need medication")
                
                st.divider()
                
                # COMMUNICATIONS - Fully Editable
                st.subheader("📧 Communications (Editable)", divider="green")
                
                # Show communications from draft or allow editing empty fields
                if comms_draft:
                    initial_subject = comms_draft.get('email_subject', '')
                    initial_body = comms_draft.get('email_body', '')
                    initial_whatsapp = comms_draft.get('whatsapp_message', '')
                else:
                    initial_subject = ''
                    initial_body = ''
                    initial_whatsapp = ''
                
                st.session_state.comms_edits["email_subject"] = st.text_input(
                    "Email Subject",
                    value=st.session_state.comms_edits.get("email_subject") or initial_subject,
                    key="edit_email_subject"
                )
                
                st.session_state.comms_edits["email_body"] = st.text_area(
                    "Email Body (HTML)",
                    value=st.session_state.comms_edits.get("email_body") or initial_body,
                    height=500,
                    key="edit_email_body",
                    help="Can include HTML formatting"
                )
                
                st.session_state.comms_edits["whatsapp_message"] = st.text_area(
                    "WhatsApp Message",
                    value=st.session_state.comms_edits.get("whatsapp_message") or initial_whatsapp,
                    height=400,
                    key="edit_whatsapp_message",
                    help="Keep under 1600 characters"
                )
                
                if not comms_draft:
                    st.info("ℹ️ Communications will be auto-generated and populated here once workflow completes")
                
                st.divider()
                
                # CALENDAR EVENTS - Fully Editable
                st.subheader("📅 Calendar Events (Editable)", divider="green")
                if calendar_plan:
                    for idx, event in enumerate(calendar_plan):
                        with st.expander(f"Event {idx + 1}: {event.get('event_title')}", expanded=True):
                            col_cal1, col_cal2 = st.columns(2)
                            
                            with col_cal1:
                                st.session_state.calendar_edits[idx] = {
                                    "event_title": st.text_input(
                                        f"Event Title [{idx}]",
                                        value=st.session_state.calendar_edits.get(idx, {}).get("event_title", event.get('event_title')),
                                        key=f"cal_title_{idx}"
                                    ),
                                    "start_time": st.text_input(
                                        f"Start Time [{idx}] (ISO 8601)",
                                        value=st.session_state.calendar_edits.get(idx, {}).get("start_time", event.get('start_time')),
                                        key=f"cal_start_{idx}",
                                        help="e.g., 2025-01-20T14:00:00"
                                    ),
                                }
                            
                            with col_cal2:
                                st.session_state.calendar_edits[idx]["duration_minutes"] = st.number_input(
                                    f"Duration (minutes) [{idx}]",
                                    min_value=5,
                                    max_value=480,
                                    value=st.session_state.calendar_edits.get(idx, {}).get("duration_minutes", event.get('duration_minutes', 30)),
                                    key=f"cal_duration_{idx}"
                                )
                                st.session_state.calendar_edits[idx]["location"] = st.text_input(
                                    f"Location [{idx}]",
                                    value=st.session_state.calendar_edits.get(idx, {}).get("location", event.get('location', '')),
                                    key=f"cal_location_{idx}"
                                )
                            
                            st.session_state.calendar_edits[idx]["description"] = st.text_area(
                                f"Description [{idx}]",
                                value=st.session_state.calendar_edits.get(idx, {}).get("description", event.get('description', '')),
                                height=60,
                                key=f"cal_desc_{idx}"
                            )
                else:
                    st.info("✅ No calendar events scheduled")
                
                st.divider()
                
                # DIAGNOSIS CODES - Read-only display (no checkboxes)
                st.subheader("🏥 Diagnosis Codes (ICD-10) - Reference Only", divider="blue")
                st.caption("✏️ These codes were auto-generated from the assessment. To modify, use rejection feedback.")
                
                if icd10_codes:
                    for i, code in enumerate(icd10_codes, 1):
                        with st.container():
                            col_code, col_score = st.columns([4, 1])
                            with col_code:
                                st.markdown(f"**{i}. {code.get('code')}** — {code.get('description')}")
                                st.caption(f"📁 Category: {code.get('category', 'N/A')}")
                            with col_score:
                                score = code.get('similarity_score', 0)
                                color = "🟢" if score > 0.8 else "🟡" if score > 0.6 else "🟠"
                                st.metric("Match", f"{color} {score:.0%}")
                        if i < len(icd10_codes):
                            st.markdown("---")
                else:
                    st.info("✅ No diagnosis codes were auto-generated for this consultation")
                
                st.divider()
                
                # APPROVAL BUTTONS
                col_approve, col_reject, col_export = st.columns([1, 1, 1])
                
                with col_approve:
                    if st.button(
                        "✅ Approve & Execute",
                        use_container_width=True,
                        type="primary",
                        help="Execute the approved plan with any edits"
                    ):
                        with st.spinner("⏳ Executing workflow with your approvals..."):
                            # Build approval payload with typed edits
                            approval_payload = {
                                "is_approved": True,
                                "doctor_notes": doctor_notes,
                                "rx_edits": [
                                    {
                                        "index": idx,
                                        "drug_name": edits.get("drug_name"),
                                        "dosage": edits.get("dosage"),
                                        "frequency": edits.get("frequency"),
                                        "duration": edits.get("duration"),
                                        "notes": edits.get("notes"),
                                        "action": "edit"
                                    }
                                    for idx, edits in st.session_state.rx_edits.items()
                                ] if st.session_state.rx_edits else None,
                                "comms_edits": st.session_state.comms_edits if any(st.session_state.comms_edits.values()) else None,
                                "calendar_edits": [
                                    {
                                        "index": idx,
                                        "event_title": edits.get("event_title"),
                                        "start_time": edits.get("start_time"),
                                        "duration_minutes": edits.get("duration_minutes"),
                                        "description": edits.get("description"),
                                        "location": edits.get("location"),
                                        "action": "edit"
                                    }
                                    for idx, edits in st.session_state.calendar_edits.items()
                                ] if st.session_state.calendar_edits else None,
                                "icd10_overrides": None,
                                "doctor_edits": None
                            }
                            
                            exec_result = make_request(
                                "POST",
                                f"execute/{st.session_state.thread_id}",
                                json=approval_payload
                            )
                            
                            if exec_result:
                                st.session_state.workflow_status = "completed"
                                st.success("✅ Plan executed successfully with your approvals!")
                                st.info("📈 View detailed results in the **Results** tab.")
                                time.sleep(2)
                                st.rerun()
                
                with col_reject:
                    if st.button(
                        "❌ Reject & Re-analyze",
                        use_container_width=True,
                        help="Send back for revision with structured feedback"
                    ):
                        # Save current plan for comparison after reanalysis
                        st.session_state.pre_rejection_plan = {
                            "rx_plan": [item.model_dump() if hasattr(item, 'model_dump') else item for item in (rx_plan or [])],
                            "comms_draft": comms_draft.copy() if comms_draft else None,
                            "calendar_plan": [item.model_dump() if hasattr(item, 'model_dump') else item for item in (calendar_plan or [])],
                        }
                        st.session_state.show_rejection_form = True
                        st.rerun()
                    
                    # Show structured rejection form if button was clicked
                    if st.session_state.show_rejection_form:
                        with st.form("rejection_form"):
                            st.error("⚠️ **Rejection Feedback - Please Provide Details**")
                            
                            # Rejection Category
                            rejection_category = st.selectbox(
                                "Rejection Category *",
                                options=[
                                    "clinical_safety",
                                    "documentation_error",
                                    "regulatory_compliance",
                                    "communication_failure",
                                    "other"
                                ],
                                help="Primary reason for rejection"
                            )
                            
                            # Severity Level
                            severity = st.selectbox(
                                "Severity *",
                                options=["critical", "high", "medium", "low"],
                                index=2,  # Default to "medium"
                                help="Critical = patient harm risk (escalates to senior physician)"
                            )
                            
                            # Affected Components
                            affected_components = st.multiselect(
                                "Affected Components *",
                                options=[
                                    "diagnosis",
                                    "icd10_codes",
                                    "prescriptions",
                                    "follow_up_plan",
                                    "referrals",
                                    "patient_communications",
                                    "calendar_events"
                                ],
                                help="Select which outputs need re-analysis"
                            )
                            
                            # Clinical Rationale
                            clinical_rationale = st.text_area(
                                "Clinical Rationale * (min 10 characters)",
                                placeholder="Explain why this plan is unsafe/incorrect...\ne.g., 'Patient has Stage 3 CKD. Metformin dose must be reduced to avoid lactic acidosis risk.'",
                                height=100
                            )
                            
                            # Required Corrections
                            required_corrections = st.text_area(
                                "Corrective Instructions for AI Agents",
                                placeholder="Specific guidance for re-analysis...\ne.g., 'Patient eGFR 45 ml/min. Reduce metformin to 500mg BID max. Add renal function monitoring note.'",
                                height=80
                            )
                            
                            # Additional Context (optional JSON)
                            with st.expander("Additional Clinical Context (Optional)"):
                                additional_context_text = st.text_area(
                                    "Lab values, imaging results, etc. (JSON format)",
                                    placeholder='{"eGFR": "45", "creatinine": "1.8", "weight_kg": "85"}',
                                    height=60
                                )
                            
                            col_confirm, col_cancel = st.columns(2)
                            with col_confirm:
                                submit_reject = st.form_submit_button("✅ Submit Rejection", type="primary", use_container_width=True)
                            with col_cancel:
                                cancel_reject = st.form_submit_button("❌ Cancel", use_container_width=True)
                            
                            if submit_reject:
                                # Validate required fields
                                validation_errors = []
                                if not clinical_rationale or len(clinical_rationale) < 10:
                                    validation_errors.append("Clinical rationale is required (min 10 characters)")
                                if not affected_components:
                                    validation_errors.append("Please select at least one affected component")
                                
                                if validation_errors:
                                    for error in validation_errors:
                                        st.error(f"❌ {error}")
                                else:
                                    # Parse additional context
                                    additional_context = None
                                    if additional_context_text.strip():
                                        try:
                                            additional_context = json.loads(additional_context_text)
                                        except json.JSONDecodeError:
                                            st.error("❌ Additional context must be valid JSON")
                                            st.stop()
                                    
                                    # Build structured rejection payload
                                    rejection_payload = {
                                        "rejection_feedback": {
                                            "rejection_category": rejection_category,
                                            "severity": severity,
                                            "affected_components": affected_components,
                                            "clinical_rationale": clinical_rationale,
                                            "specific_errors": [],  # Can be extended in future
                                            "required_corrections": required_corrections if required_corrections.strip() else None,
                                            "additional_context": additional_context,
                                            "rejecting_physician_id": st.session_state.get("doctor_id", "doc_unknown"),
                                            "regulatory_flags": []
                                        }
                                    }
                                    
                                    with st.spinner("🔄 Processing rejection and triggering targeted re-analysis..."):
                                        reject_result = make_request(
                                            "POST",
                                            f"reject/{st.session_state.thread_id}",
                                            json=rejection_payload
                                        )
                                        
                                        if reject_result:
                                            if reject_result.get("requires_escalation"):
                                                st.error("⚠️ **CRITICAL REJECTION - Escalated to Senior Physician**")
                                                st.info(reject_result.get("message", "Escalation in progress"))
                                                st.warning("This case requires senior physician review. Further actions are blocked.")
                                                st.session_state.show_rejection_form = False
                                                st.session_state.state_data = None
                                                time.sleep(3)
                                                st.rerun()
                                            else:
                                                # Re-analysis successful
                                                st.success(f"✅ {reject_result.get('message', 'Re-analysis complete')}")
                                                st.info(f"""
                                                **Re-analysis Details:**
                                                - Revision #{reject_result.get('revision_count', 1)}
                                                - Auto-retry attempt: {reject_result.get('auto_retry_count', 1)}
                                                - Affected components: {', '.join(affected_components)}
                                                """)
                                                
                                                # Set banner to show on next render
                                                st.session_state.show_reanalysis_banner = True
                                                st.session_state.last_revision = reject_result.get('revision_count', 1)
                                                st.session_state.show_rejection_form = False
                                                st.session_state.state_data = None  # Force state refresh
                                                
                                                st.info("📋 Refreshing to show updated plan...")
                                                time.sleep(2)
                                                st.rerun()
                                        else:
                                            st.error("❌ Failed to process rejection. Please try again or contact support.")
                            
                            if cancel_reject:
                                st.session_state.show_rejection_form = False
                                st.rerun()
                
                with col_export:
                    if st.button(
                        "📋 Export Plan",
                        use_container_width=True,
                        help="Export as JSON"
                    ):
                        export_data = {
                            "rx_plan": rx_plan,
                            "comms_draft": comms_draft,
                            "calendar_plan": calendar_plan,
                            "icd10_codes": icd10_codes,
                            "doctor_notes": doctor_notes
                        }
                        st.download_button(
                            label="Download JSON",
                            data=json.dumps(export_data, indent=2),
                            file_name=f"approval_{st.session_state.thread_id[:8]}.json",
                            mime="application/json"
                        )

# ============================================================================
# TAB 4: Results Dashboard
# ============================================================================

with tab4:
    st.header("📈 Execution Results", divider="rainbow")
    st.markdown("**Complete results and delivery status of consultation recommendations.**", help="View what was sent to the patient via email, WhatsApp, and calendar invitations.")
    
    if not st.session_state.thread_id:
        st.warning("⚠️ **No Consultation to Display**")
        st.info("Submit a new consultation in the **Analyze** tab to view results here.")
    else:
        state_result = make_request("GET", f"state/{st.session_state.thread_id}")
        
        if not state_result:
            st.error("❌ Could not fetch results")
        else:
            status = state_result.get("status", "unknown")
            
            if status != "completed":
                st.info(f"⏳ Consultation status: **{status.replace('_', ' ').title()}**")
                st.markdown("Execution results will appear here once the workflow completes.")
            else:
                # Success banner
                st.success("✅ Consultation completed successfully!")
                
                # Key metrics
                st.subheader("📊 Summary Metrics", divider="green")
                
                # Extract drafts from nested structure
                drafts = state_result.get("drafts", {})
                rx_plan = drafts.get("rx_plan", [])
                icd10_codes = state_result.get("icd10_codes", [])
                calendar_plan = drafts.get("calendar", [])
                
                metric_cols = st.columns(4)
                with metric_cols[0]:
                    st.metric("Prescriptions", len(rx_plan))
                with metric_cols[1]:
                    st.metric("Diagnoses", len(icd10_codes))
                with metric_cols[2]:
                    st.metric("Calendar Events", len(calendar_plan))
                with metric_cols[3]:
                    exec_results = state_result.get("execution_results", {})
                    sent_count = sum([
                        exec_results.get("email_sent", False),
                        exec_results.get("whatsapp_sent", False),
                        exec_results.get("calendar_events_created", 0)
                    ])
                    st.metric("Deliverables", sent_count)
                
                st.divider()
                
                # Detailed results
                st.subheader("📋 Detailed Results", divider="blue")
                
                # Prescriptions
                with st.expander("💊 Prescription Plan", expanded=True):
                    if rx_plan:
                        for i, rx in enumerate(rx_plan, 1):
                            with st.container():
                                col1, col2 = st.columns([2, 1])
                                with col1:
                                    st.success(f"**Rx {i}: {rx.get('drug_name')}**")
                                    details = f"**Dosage:** {rx.get('dosage')} | **Frequency:** {rx.get('frequency').replace('_', ' ').title()} | **Duration:** {rx.get('duration')}"
                                    st.caption(details)
                                    if rx.get('notes'):
                                        st.info(f"💡 {rx.get('notes')}")
                                with col2:
                                    st.write("")
                    else:
                        st.info("No prescriptions in this consultation")
                
                # Communications Sent
                with st.expander("📧 Communications Delivered", expanded=True):
                    exec_results = state_result.get("execution_results", {})
                    comms_draft = drafts.get("comms")
                    
                    if not comms_draft:
                        st.warning("⚠️ No communication details available")
                    else:
                        # Email Section
                        if exec_results.get("email_sent"):
                            st.success("✅ **Email Sent Successfully**")
                        else:
                            st.info("📧 **Email** (Status: Pending/Failed)")
                        
                        st.markdown(f"**📬 Recipient:** {state_result.get('patient_context', {}).get('email', 'N/A')}")
                        st.markdown(f"**📨 Subject:** {comms_draft.get('email_subject', 'N/A')}")
                        
                        with st.expander("📄 View Full Email Content", expanded=False):
                            st.markdown(comms_draft.get('email_body', '_No content_'), unsafe_allow_html=True)
                        
                        st.divider()
                        
                        # WhatsApp Section
                        if exec_results.get("whatsapp_sent"):
                            st.success(f"✅ **WhatsApp Sent Successfully**")
                            whatsapp_sid = exec_results.get('whatsapp_sent')
                            if isinstance(whatsapp_sid, str) and whatsapp_sid not in ['True', 'true']:
                                st.caption(f"Twilio SID: `{whatsapp_sid}`")
                        else:
                            st.info("💬 **WhatsApp** (Status: Pending/Failed)")
                        
                        st.markdown(f"**📱 Recipient:** {state_result.get('patient_context', {}).get('phone', 'N/A')}")
                        
                        with st.expander("💬 View WhatsApp Message", expanded=False):
                            whatsapp_msg = comms_draft.get('whatsapp_message', '_No message_')
                            st.text_area(
                                "Message Content",
                                value=whatsapp_msg,
                                height=150,
                                disabled=True,
                                label_visibility="collapsed"
                            )
                        
                        st.divider()
                        
                        # Calendar Section
                        calendar_created = exec_results.get("calendar_events_created", 0)
                        if calendar_created > 0:
                            st.success(f"✅ **Calendar Invitations Sent** ({calendar_created} event(s))")
                            for idx, event in enumerate(calendar_plan, 1):
                                st.info(f"📅 **Event {idx}:** {event.get('event_title')} — {event.get('start_time')[:10]} ({event.get('duration_minutes')}min)")
                        else:
                            st.info("📅 **Calendar** (Status: No events or pending)")
                
                # ICD-10 Codes
                with st.expander("🏥 Diagnosis Codes (ICD-10)"):
                    if icd10_codes:
                        for code in icd10_codes:
                            st.info(f"**{code.get('code')}** - {code.get('description')}")
                            st.caption(f"Similarity Score: {code.get('similarity_score', 0):.1%}")
                    else:
                        st.caption("No diagnosis codes retrieved")
                
                st.divider()
                
                # Execution Timestamp
                exec_ts = state_result.get("execution_timestamp")
                if exec_ts:
                    st.caption(f"✅ Executed at: {exec_ts}")
                
                # Export Options
                st.subheader("💾 Export Options", divider="blue")
                col_export1, col_export2, col_export3 = st.columns(3)
                
                with col_export1:
                    if st.button("📥 Download as JSON", use_container_width=True):
                        st.download_button(
                            label="JSON Report",
                            data=json.dumps(state_result, indent=2),
                            file_name=f"careflow_consultation_{st.session_state.thread_id[:8]}.json",
                            mime="application/json",
                            use_container_width=True
                        )
                
                with col_export2:
                    if st.button("📄 View Full State", use_container_width=True):
                        st.json(state_result)

# ============================================================================
# Footer
# ============================================================================

st.divider()
st.markdown(
    """
    <div style="text-align: center; color: #666; padding: 20px; font-size: 14px; line-height: 1.8;">
        <p style="margin: 0; font-weight: 600; color: #333;">CareFlow Agentic Orchestrator</p>
        <p style="margin: 5px 0; font-size: 13px;">v1.0 | Built with ❤️ using Streamlit</p>
        <p style="margin: 5px 0; font-size: 12px;">
            <span style="color: #667eea;">API</span>: <code style="background: #f0f0f0; padding: 2px 6px; border-radius: 3px; font-size: 12px;">{api_url}</code>
        </p>
    </div>
    """.format(api_url=st.session_state.api_url),
    unsafe_allow_html=True
)
