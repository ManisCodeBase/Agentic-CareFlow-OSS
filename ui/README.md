# CareFlow UI - Streamlit Playground

This folder contains all UI-related files for the CareFlow Agentic Orchestrator application.

## Contents

- **app_playground.py** - Main Streamlit application with 4 tabs:
  - Tab 1: Analyze - Submit SOAP consultations
  - Tab 2: Monitor - Real-time workflow monitoring
  - Tab 3: Approve & Execute - Full plan review and editing
  - Tab 4: Results - View execution results and delivery status

- **ui_components.py** - Reusable UI component classes:
  - ConsultationCard - Card rendering for medical items
  - StatusIndicator - Status badges and timeline visualization
  - DataVisualization - Enhanced data display
  - ExecutionSummary - Metrics and delivery status
  - FormBuilder - Dynamic form utilities
  - ExportUtilities - Report generation
  - APIClient - Centralized API communication

- **ui_components_clean.py** - Clean, optimized component library

- **requirements_ui.txt** - Streamlit dependencies

- **run_ui.bat** - Windows startup script

- **run_ui.sh** - Unix/Linux/Mac startup script

## Quick Start

### Windows
```bash
cd ui
run_ui.bat
```

### Linux/Mac
```bash
cd ui
./run_ui.sh
```

### Manual
```bash
cd ui
pip install -r requirements_ui.txt
streamlit run app_playground.py
```

## Configuration

The UI connects to the FastAPI backend at `http://127.0.0.1:9000` by default.

To change the API URL, use the **Configuration** section in the left sidebar.

## Features

### Tab 1: Analyze
- Patient information entry (name, email, phone)
- SOAP note submission (Subjective, Objective, Assessment, Plan)
- 3 example SOAP notes for quick testing
- Auto-generates consultation ID and thread ID

### Tab 2: Monitor
- Real-time workflow status tracking
- Component-wise result display:
  - Pharmacist (Prescriptions)
  - Coder (ICD-10 Diagnosis Codes)
  - Communications (Email & WhatsApp drafts)
  - Scheduler (Calendar events)
- Auto-refresh capability (polls every 3 seconds)
- Elapsed time tracking

### Tab 3: Approve & Execute
- Full plan review with inline editing
- Doctor's review notes (audit trail)
- Editable prescriptions:
  - Drug name, dosage, frequency, duration, notes
- Editable communications:
  - Email subject and body (HTML support)
  - WhatsApp message (up to 1600 characters)
- Editable calendar events:
  - Event title, start time (ISO 8601), duration, location, description
- Read-only diagnosis codes with similarity scores
- Approval buttons:
  - ✅ Approve & Execute - Process with doctor's edits
  - ❌ Reject & Re-analyze - Send back for revision
  - 📋 Export Plan - Download plan as JSON

### Tab 4: Results
- Execution completion status
- Summary metrics (prescriptions, diagnoses, events, deliverables)
- Detailed results per component:
  - Prescription plan with full details
  - Communications delivery status (email, WhatsApp, calendar)
  - ICD-10 codes with similarity scores
- Delivery status tracking
- Export options (JSON download, view full state)

## API Integration

The UI communicates with the backend via these endpoints:

- `POST /api/v1/analyze` - Submit consultation
- `GET /api/v1/state/{thread_id}` - Fetch workflow state
- `POST /api/v1/execute/{thread_id}` - Execute with approvals

## Session Management

Session state includes:
- consultation_id - Unique consultation identifier
- thread_id - LangGraph thread ID
- workflow_status - Current workflow stage
- state_data - Cached workflow state
- api_url - Backend API base URL
- rx_edits, calendar_edits, comms_edits - Doctor's edits during approval

## Styling

Modern color palette:
- Primary: #667eea (Purple-Blue)
- Secondary: #764ba2 (Purple)
- Success: #10b981 (Green)
- Warning: #f59e0b (Amber)
- Error: #ef4444 (Red)
- Info: #3b82f6 (Blue)

Custom CSS provides card styling, status indicators, and responsive layouts.

## Troubleshooting

**"Cannot connect to API"**
- Ensure the FastAPI backend is running on port 9000
- Check the API URL in the Configuration sidebar
- Use "Test Connection" to verify

**"No active consultation"**
- Submit a consultation in the Analyze tab first
- Check that the thread_id is shown in the sidebar

**Slow performance**
- Try disabling auto-refresh in Monitor tab
- Check network connection to API
- Ensure PostgreSQL database is responsive

## Development

To modify the UI:
1. Edit `app_playground.py` for main layout and logic
2. Edit `ui_components.py` for reusable components
3. Reload Streamlit: Press 'r' in the terminal

For debugging, enable Streamlit's debug mode:
```bash
streamlit run app_playground.py --logger.level=debug
```

## Documentation

See parent directory for comprehensive documentation:
- ENHANCED_APPROVAL_WORKFLOW.md - Approval workflow details
- COMPONENT_RESULTS_MAPPING_FIX.md - Component data structure
- UI_ARCHITECTURE.md - UI architecture and design
