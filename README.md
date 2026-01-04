# 🏥 Agentic-CareFlow-OSS

[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109.0-green.svg)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-latest-orange.svg)](https://github.com/langchain-ai/langgraph)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Version:** 1.0.0 | **Status:** ✅ Production Ready | **License:** MIT

A Human-in-the-Loop (HITL) AI backend for automating post-consultation healthcare workflows using parallel agentic orchestration.

## Quick Start

### Prerequisites
- Python 3.11+
- PostgreSQL 15+
- API Keys: OpenAI, SendGrid, Twilio, Google Calendar

### Setup

```bash
# Clone and install
git clone <repo>
cd Agentic-CareFlow-OSS
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Initialize database
python scripts/init_db.py

# Run backend
uvicorn main:app --reload  # http://localhost:8000

# Run UI (in separate terminal)
cd ui
streamlit run app_playground.py  # http://localhost:8501
```

## Architecture

**Parallel Agent Execution:**

![Workflow Diagram](workflow_diagram.png)

```
START → [Coder ∥ Pharmacist ∥ Comms ∥ Scheduler] → Aggregator → ⚠️ INTERRUPT
                                                                      ↓
                                                    Approval: Executor → END
                                                    Rejection: Feedback Processor → Targeted Reanalysis → Aggregator
```

**Features:**
- 🤖 **Parallel agents** run simultaneously (~40% faster than sequential)
- 🛑 **Human-in-the-Loop** interrupts at approval & rejection points
- ✏️ **Full editing** of prescriptions, communications, calendar events
- 💾 **PostgreSQL persistence** for resumption after interruptions
- 🔄 **Targeted re-analysis** re-runs only affected agents on rejection
- 🔐 **Type-safe** with Pydantic validation throughout
- 📊 **Audit trail** with doctor notes and change tracking

## API Endpoints

### 1. Submit Consultation
```bash
POST /api/v1/analyze
```
**Request:**
```json
{
  "consultation_id": "uuid",
  "patient_id": "string",
  "doctor_id": "string",
  "soap_note": {
    "subjective": "...",
    "objective": "...",
    "assessment": "...",
    "plan": "..."
  },
  "patient_context": {
    "full_name": "...",
    "email": "...",
    "phone": "..."
  }
}
```

**Response (202 Accepted):**
```json
{
  "status": "processing",
  "thread_id": "uuid"
}
```

### 2. Check State
```bash
GET /api/v1/state/{thread_id}
```

Returns current status: `ingested`, `awaiting_approval`, `completed`, or `failed`

### 3. Approve & Execute
```bash
POST /api/v1/execute/{thread_id}
```

**Request:**
```json
{
  "is_approved": true,
  "doctor_notes": "...",
  "rx_edits": [
    {
      "index": 0,
      "dosage": "200mg",
      "frequency": "twice_daily"
    }
  ],
  "comms_edits": {
    "email_subject": "...",
    "email_body": "...",
    "whatsapp_message": "..."
  },
  "calendar_edits": [...]
}
```

### 4. Reject & Re-analyze
```bash
POST /api/v1/reject/{thread_id}
```

**Request:**
```json
{
  "rejection_feedback": {
    "rejection_category": "clinical_safety",
    "severity": "high|medium|low|critical",
    "affected_components": ["prescriptions", "calendar_events"],
    "clinical_rationale": "...",
    "required_corrections": "...",
    "rejecting_physician_id": "..."
  }
}
```

## Project Structure

```
├── main.py                    # FastAPI entry point
├── requirements.txt           # Python dependencies
├── .env.example              # Environment template
│
├── graph/
│   ├── workflow.py           # LangGraph topology with conditional routing
│   ├── nodes.py              # Agent implementations (8 nodes)
│   └── state.py              # AgentState (Pydantic)
│
├── schemas/
│   └── medical.py            # Data models (SOAP, ICD-10, prescriptions, etc.)
│
├── services/
│   ├── integrations.py       # SendGrid, Twilio, Google Calendar
│   ├── icd10_service.py      # ICD-10 RAG via Chroma
│   └── audio_processing.py   # Audio → SOAP transcription
│
├── ui/
│   ├── app_playground.py     # Streamlit UI (4 tabs)
│   └── ui_components.py      # Reusable components
│
├── scripts/
│   ├── init_db.py           # Database setup
│   └── init_db.sql          # Schema definition
│
├── postman/
│   └── CareFlow-Collection.json
│
├── tests/
│   └── test_rejection_flow.py
│
└── certs/                     # Credentials (git-ignored)
```

## Workflow Nodes

| Node | Purpose | Status |
|------|---------|--------|
| **Coder** | Extract ICD-10 diagnosis codes via RAG | ✅ |
| **Pharmacist** | Parse medications from plan, validate doses | ✅ |
| **Comms** | Draft emails & WhatsApp messages | ✅ |
| **Scheduler** | Create follow-up calendar events | ✅ |
| **Aggregator** | Merge parallel outputs, check for errors | ✅ |
| **Feedback Processor** | Process rejection, check escalation/retry limits | ✅ |
| **Targeted Reanalysis** | Re-run only affected agents with corrections | ✅ |
| **Executor** | Send emails, SMS, create calendar invites | ✅ |

## Rejection Flow

**With proper circuit breaker:**
1. Doctor rejects → Feedback Processor analyzes feedback
2. If `severity == critical` → **STOP** (escalate to senior physician)
3. If `auto_retry_count > max_retries` → **STOP** (escalate)
4. Otherwise → Targeted Reanalysis (re-run affected agents only)
5. Loop back to Aggregator for doctor review
6. Approve → Executor, Reject → repeat

## Configuration

### Environment Variables
```bash
DATABASE_URL=postgresql://user:password@localhost:5432/careflow_db
OPENAI_API_KEY=sk-...
SENDGRID_API_KEY=SG...
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
TWILIO_WHATSAPP_NUMBER=+1...
GOOGLE_CALENDAR_CREDENTIALS_PATH=./certs/google_calendar_creds.json
```

### Database Setup
```bash
python scripts/init_db.py
```

## Testing

```bash
# Run all tests
pytest

# Test rejection flow specifically
pytest tests/test_rejection_flow.py -v

# With coverage
pytest --cov=. --cov-report=html
```

## Deployment

### Docker
```bash
docker-compose up -d
```


## Key Design Decisions

1. **Pydantic over TypedDict** → Runtime validation, better error messages
2. **Parallel Agents** → 40% latency reduction vs sequential
3. **PostgreSQL Persistence** → ACID compliance, resumption after interruption
4. **Conditional Routing** → Proper circuit breaker for rejection flows
5. **Targeted Re-analysis** → Only affected agents re-run, saving compute

## Standards & Best Practices

✅ **HIPAA-Ready** - Audit trails, state persistence, error logging  
✅ **Type-Safe** - Full Pydantic validation  
✅ **Resilient** - Independent agent failures, graceful degradation  
✅ **Observable** - Structured JSON logging throughout  

## Monitoring

All logs include timestamps, component names, and context:
```json
{
  "timestamp": "2026-01-05T10:30:45Z",
  "component": "[FEEDBACK_PROCESSOR]",
  "message": "Severity: high, Category: clinical_safety",
  "level": "INFO"
}
```

## Support & Contact

**Get Help:**
- 📧 **Email:** manifordev@gmail.com
- 💼 **LinkedIn:** [www.linkedin.com/in/manifordev](https://www.linkedin.com/in/manifordev)
- 📞 **Phone:** +91-9705519009

For technical issues:
- Check [CONTRIBUTING.md](CONTRIBUTING.md)
- Review existing [tests](tests/)
- Check error logs in application startup

## License

MIT License - See [LICENSE](LICENSE)

---

**Built with ❤️ using** FastAPI • LangGraph • Pydantic • PostgreSQL • SendGrid • Twilio • Google Calendar

**By:** Manikanta Neerukattu

**Last Updated:** January 5, 2026
