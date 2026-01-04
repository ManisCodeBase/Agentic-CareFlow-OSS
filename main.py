"""
FastAPI Application - CareFlow Agentic Orchestrator Backend.

Endpoints:
- POST /api/v1/analyze: Initiate workflow
- GET /api/v1/state/{thread_id}: Poll workflow state
- POST /api/v1/execute/{thread_id}: Resume and execute approved plan
"""

import os
import logging
from contextlib import asynccontextmanager
from typing import Dict, Any, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from dotenv import load_dotenv

from schemas.medical import ConsultationInput, ExecutionApproval, RejectionRequest
from graph.state import AgentState
from graph.workflow import build_graph, invoke_graph, resume_graph, get_graph_state, save_workflow_png
from services.audio_processing import router as audio_router

# ============================================================================
# Configure Logging
# ============================================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Load environment variables from .env (for local development)
load_dotenv()

# ============================================================================
# Global Graph Instance
# ============================================================================
compiled_graph = None
ENGINE_NOT_INITIALIZED = "Workflow engine not initialized"


# ============================================================================
# Lifespan Context Manager (FastAPI v0.93+)
# ============================================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Initialize and cleanup resources on app startup/shutdown.
    """
    # Startup
    logger.info("🚀 CareFlow Agentic Orchestrator starting...")
    global compiled_graph

    db_connection_string = os.getenv(
        "DATABASE_URL",
        "postgresql://user:password@localhost:5432/careflow_db",
    )

    try:
        from langgraph.checkpoint.postgres import PostgresSaver
        # Keep the PostgresSaver context OPEN for the entire app lifetime
        # Enter the context manually and store both CM and the active checkpointer
        saver_cm = PostgresSaver.from_conn_string(db_connection_string)
        checkpointer = saver_cm.__enter__()
        app.state._checkpointer_cm = saver_cm
        app.state._checkpointer = checkpointer
        # Ensure checkpoint tables exist (if library supports setup)
        try:
            if hasattr(checkpointer, "setup"):
                checkpointer.setup()
            elif hasattr(checkpointer, "create_tables"):
                checkpointer.create_tables()
        except Exception as setup_err:
            logger.info(f"ℹ️ Postgres checkpoint tables will be created lazily: {setup_err}")

        compiled_graph = build_graph(checkpointer)
        logger.info("✅ Graph compiled and PostgreSQL persistence configured")
    except Exception as e:
        logger.warning(f"⚠️ Postgres checkpointer unavailable: {str(e)}. Falling back to in-memory.")
        from langgraph.checkpoint.memory import MemorySaver
        checkpointer = MemorySaver()
        compiled_graph = build_graph(checkpointer)
        logger.info("✅ Graph compiled with in-memory persistence (no DB)")

    # Generate native LangGraph PNG visualization at startup
    if compiled_graph and not os.getenv("SUPPRESS_WORKFLOW_DIAGRAM"):
        print("\n" + "=" * 80)
        print(" 🚀 CareFlow Agentic Orchestrator - Workflow Diagram (Native LangGraph)")
        print("=" * 80 + "\n")
        
        try:
            png_path = save_workflow_png(compiled_graph, "workflow_diagram.png")
            if png_path:
                print(f"✅ Workflow diagram saved to {png_path}")
                print("   Open the PNG file to view the diagram\n")
        except Exception as e:
            logger.debug(f"Could not generate PNG diagram: {e}")
        
        print("=" * 80 + "\n")

    yield

    # Shutdown
    logger.info("🛑 CareFlow Agentic Orchestrator shutting down...")
    # Close checkpointer context manager if present
    try:
        cm = getattr(app.state, "_checkpointer_cm", None)
        if cm and hasattr(cm, "__exit__"):
            cm.__exit__(None, None, None)
    except Exception:
        pass


# ============================================================================
# FastAPI App Initialization
# ============================================================================
app = FastAPI(
    title="CareFlow Agentic Orchestrator",
    description="Human-in-the-Loop AI backend for post-consultation workflows",
    version="1.0.0",
    lifespan=lifespan,
)

# ============================================================================
# CORS Configuration
# ============================================================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins (development only - restrict in production)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(audio_router)


# ============================================================================
# Health Check
# ============================================================================
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "service": "CareFlow Agentic Orchestrator",
        "version": "1.0.0",
    }


# ============================================================================
# Endpoint 1: Initialize Analysis (Mobile App Entry Point)
# ============================================================================
@app.post("/api/v1/analyze", status_code=202)
async def start_analysis(
    payload: ConsultationInput,
    background_tasks: BackgroundTasks,
) -> Dict[str, Any]:
    """
    Initialize agentic workflow for SOAP note analysis.
    
    **Request Body:**
    - consultation_id: Unique session ID
    - patient_id: Patient identifier
    - doctor_id: Physician identifier
    - soap_note: Structured SOAP note (subjective, objective, assessment, plan)
    - patient_context: (Optional) Patient demographics
    
    **Response:**
    - 202 Accepted
    - thread_id: LangGraph thread ID for state polling
    - status: "processing"
    
    **Flow:**
    1. Creates AgentState from payload
    2. Invokes graph asynchronously
    3. Runs until interrupt_before=['executor']
    4. Returns thread_id immediately (fire-and-forget)
    5. Client polls GET /state/{thread_id} for results
    
    **Example:**
    ```bash
    curl -X POST http://localhost:8000/api/v1/analyze \\
      -H "Content-Type: application/json" \\
      -d '{
        "consultation_id": "550e8400-e29b-41d4-a716-446655440000",
        "patient_id": "123",
        "doctor_id": "doc_456",
        "soap_note": { ... },
        "patient_context": { ... }
      }'
    ```
    """
    logger.info(f"[ANALYZE] Received consultation {payload.consultation_id}")

    try:
        # Validate graph is initialized
        if compiled_graph is None:
            logger.error("[ANALYZE] Graph not initialized")
            raise HTTPException(status_code=503, detail=ENGINE_NOT_INITIALIZED)

        # Create initial state
        initial_state = AgentState(
            consultation_id=payload.consultation_id,
            thread_id=payload.consultation_id,  # Use consultation_id as thread_id
            patient_id=payload.patient_id,
            doctor_id=payload.doctor_id,
            soap_note=payload.soap_note,
            patient_context=payload.patient_context,
            status="ingested",
        )

        logger.info(f"[ANALYZE] Initial state created for {payload.consultation_id}")

        # Run graph in background (fire-and-forget)
        # Graph runs until interrupt_before=['executor']
        background_tasks.add_task(
            _run_workflow,
            compiled_graph,
            initial_state,
            payload.consultation_id,
        )

        logger.info(f"[ANALYZE] Workflow queued for {payload.consultation_id}")

        return {
            "status": "processing",
            "thread_id": payload.consultation_id,
            "message": "Consultation analysis initiated. Use thread_id to poll status.",
        }

    except ValidationError as e:
        logger.error(f"[ANALYZE] Validation error: {e}")
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"[ANALYZE] Unexpected error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


async def _run_workflow(compiled_graph, initial_state: AgentState, thread_id: str):
    """Background task to run workflow; calls synchronous invoke under the hood."""
    try:
        logger.info(f"[WORKFLOW] Starting for thread_id={thread_id}")
        # Run synchronous invoke in a thread to avoid blocking the event loop
        import asyncio
        await asyncio.to_thread(invoke_graph, compiled_graph, initial_state, thread_id)
        logger.info(f"[WORKFLOW] Completed for thread_id={thread_id}")
    except Exception as e:
        logger.error(f"[WORKFLOW] Error for thread_id={thread_id}: {str(e)}")


# ============================================================================
# Endpoint 2: Fetch Current State (Polling)
# ============================================================================
@app.get("/api/v1/state/{thread_id}")
async def get_current_state(thread_id: str) -> Dict[str, Any]:
    """
    Poll for workflow state and drafts.
    
    **Path Parameters:**
    - thread_id: LangGraph thread ID from /analyze response
    
    **Response:**
    - status: Current workflow status
    - drafts: All generated drafts (rx_plan, comms_draft, calendar_plan)
    - errors: Any errors encountered
    
    **Example:**
    ```bash
    curl http://localhost:8000/api/v1/state/550e8400-e29b-41d4-a716-446655440000
    ```
    
    **Possible Statuses:**
    - ingested: Initial state
    - awaiting_approval: Drafts ready for doctor review
    - completed: Execution finished successfully
    - failed: Workflow encountered errors
    """
    logger.info(f"[GET_STATE] Fetching state for {thread_id}")

    try:
        if compiled_graph is None:
            raise HTTPException(
                status_code=503,
                detail=ENGINE_NOT_INITIALIZED,
            )

        # First, try raw state fetch; if empty, return processing
        config = {"configurable": {"thread_id": thread_id}}
        try:
            raw_state = compiled_graph.get_state(config)
            if not raw_state.values:
                return {
                    "thread_id": thread_id,
                    "status": "processing",
                    "message": "No state yet for this thread. If you just started analyze, wait and poll again.",
                }
        except Exception:
            raw_state = None

        # Retrieve state from PostgreSQL via checkpointer
        state = get_graph_state(compiled_graph, thread_id)
        logger.info(f"[GET_STATE] Retrieved status={state.status}")

        state_dict = state.model_dump()
        return {
            "thread_id": thread_id,
            "status": state.status,
            "drafts": {
                "rx_plan": [item.model_dump() for item in (state.rx_plan or [])],
                "comms": state_dict.get("comms_draft"),
                "calendar": [item.model_dump() for item in (state.calendar_plan or [])],
            },
            "icd10_codes": [item.model_dump() for item in (state.icd10_codes or [])],
            "billing_flags": state.billing_flags or [],
            "errors": state.get_errors(),
        }

    except HTTPException:
        raise
    except Exception as e:
        msg = str(e)
        logger.error(f"[GET_STATE] Error: {msg}")
        # Gracefully handle missing checkpoint tables on first run
        if "relation \"checkpoints\" does not exist" in msg:
            return {
                "thread_id": thread_id,
                "status": "processing",
                "message": "State not initialized yet. Run analyze or wait for initial checkpoint.",
            }
        raise HTTPException(status_code=500, detail=msg)


# ============================================================================
# Endpoint 3: Approve and Execute Plan
# ============================================================================
@app.post("/api/v1/execute/{thread_id}", status_code=200)
async def execute_plan(
    thread_id: str,
    approval: ExecutionApproval,
) -> Dict[str, Any]:
    """
    Doctor approves plan and execution begins.
    
    **Path Parameters:**
    - thread_id: LangGraph thread ID
    
    **Request Body:**
    - is_approved: Boolean approval flag
    - doctor_edits: (Optional) Overrides to drafts (e.g., edited email body)
    
    **Response:**
    - status: Final workflow status ("completed" or "failed")
    - execution_results: Details of executed actions
    
    **Example:**
    ```bash
    curl -X POST http://localhost:9000/api/v1/execute/550e8400-e29b-41d4-a716-446655440000 \\
      -H "Content-Type: application/json" \\
      -d '{
        "is_approved": true,
        "doctor_edits": {
          "whatsapp_message": "Hi, here are your updated instructions..."
        }
      }'
    ```
    
    **Execution Actions:**
    1. Applies doctor's typed edits (prescriptions, communications, calendar events)
    2. Validates all edited data
    3. Sends email via SendGrid
    4. Sends WhatsApp via Twilio
    5. Creates/updates calendar events via Google Calendar
    6. Logs audit trail of doctor's changes
    7. Persists final state to PostgreSQL
    """
    logger.info(f"[EXECUTE] Approval received for {thread_id}, is_approved={approval.is_approved}")

    try:
        if compiled_graph is None:
            raise HTTPException(
                status_code=503,
                detail="Workflow engine not initialized",
            )

        if not approval.is_approved:
            logger.info(f"[EXECUTE] Plan rejected for {thread_id}")
            return {
                "status": "rejected",
                "message": "Plan was not approved",
            }

        # Get current state
        current_state = get_graph_state(compiled_graph, thread_id)
        
        # Prepare updated state with doctor's approval and edits
        state_dict = current_state.model_dump()
        state_dict["is_approved"] = True
        state_dict["approval_timestamp"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        state_dict["doctor_notes"] = approval.doctor_notes
        
        # Apply typed edits to prescriptions
        if approval.rx_edits:
            logger.info(f"[EXECUTE] Applying {len(approval.rx_edits)} prescription edits")
            if state_dict.get("rx_plan"):
                for rx_edit in approval.rx_edits:
                    idx = rx_edit.index
                    if 0 <= idx < len(state_dict["rx_plan"]):
                        original = state_dict["rx_plan"][idx]
                        # Apply only non-null edits
                        if rx_edit.drug_name:
                            original["drug_name"] = rx_edit.drug_name
                        if rx_edit.dosage:
                            original["dosage"] = rx_edit.dosage
                            logger.info(f"[EXECUTE] Rx {idx}: Dosage changed to {rx_edit.dosage}")
                        if rx_edit.frequency:
                            original["frequency"] = rx_edit.frequency
                        if rx_edit.duration:
                            original["duration"] = rx_edit.duration
                        if rx_edit.notes is not None:
                            original["notes"] = rx_edit.notes
        
        # Apply edits to communications
        if approval.comms_edits:
            logger.info(f"[EXECUTE] Applying communication edits")
            if state_dict.get("comms_draft"):
                comms = state_dict["comms_draft"]
                if approval.comms_edits.email_subject:
                    comms["email_subject"] = approval.comms_edits.email_subject
                    logger.info(f"[EXECUTE] Email subject updated")
                if approval.comms_edits.email_body:
                    comms["email_body"] = approval.comms_edits.email_body
                    logger.info(f"[EXECUTE] Email body updated")
                if approval.comms_edits.whatsapp_message:
                    comms["whatsapp_message"] = approval.comms_edits.whatsapp_message
                    logger.info(f"[EXECUTE] WhatsApp message updated")
        
        # Apply edits to calendar events
        if approval.calendar_edits:
            logger.info(f"[EXECUTE] Applying {len(approval.calendar_edits)} calendar event edits")
            if state_dict.get("calendar_plan"):
                for cal_edit in approval.calendar_edits:
                    idx = cal_edit.index
                    if 0 <= idx < len(state_dict["calendar_plan"]):
                        original = state_dict["calendar_plan"][idx]
                        if cal_edit.event_title:
                            original["event_title"] = cal_edit.event_title
                        if cal_edit.start_time:
                            original["start_time"] = cal_edit.start_time
                            logger.info(f"[EXECUTE] Event {idx}: Rescheduled to {cal_edit.start_time}")
                        if cal_edit.duration_minutes:
                            original["duration_minutes"] = cal_edit.duration_minutes
                        if cal_edit.description:
                            original["description"] = cal_edit.description
                        if cal_edit.location:
                            original["location"] = cal_edit.location
        
        # Override ICD-10 codes if provided
        if approval.icd10_overrides:
            logger.info(f"[EXECUTE] Applying ICD-10 code overrides")
            state_dict["icd10_codes"] = [item.model_dump() for item in approval.icd10_overrides]
        
        # Backward compatibility: apply legacy doctor_edits if provided
        if approval.doctor_edits:
            logger.info(f"[EXECUTE] Applying legacy doctor_edits")
            state_dict["doctor_edits"] = approval.doctor_edits
        
        updated_state = AgentState(**state_dict)

        logger.info(f"[EXECUTE] Resuming workflow for {thread_id} with doctor's edits")

        # Resume graph from interrupt point (executes all actions with edited data)
        final_state = resume_graph(compiled_graph, thread_id, updated_state)

        logger.info(f"[EXECUTE] Execution completed with status={final_state.status}")

        return {
            "status": final_state.status,
            "execution_results": final_state.execution_results,
            "doctor_notes": approval.doctor_notes,
            "changes_applied": {
                "prescriptions_edited": len(approval.rx_edits) if approval.rx_edits else 0,
                "communications_edited": bool(approval.comms_edits),
                "calendar_events_edited": len(approval.calendar_edits) if approval.calendar_edits else 0,
                "codes_overridden": len(approval.icd10_overrides) if approval.icd10_overrides else 0,
            },
            "errors": final_state.get_errors(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[EXECUTE] Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Endpoint 4: Reject Plan with Structured Feedback
# ============================================================================
@app.post("/api/v1/reject/{thread_id}", status_code=202)
async def reject_plan(
    thread_id: str,
    rejection: RejectionRequest,
) -> Dict[str, Any]:
    """
    Doctor rejects plan with structured feedback and triggers targeted re-analysis.
    
    **Path Parameters:**
    - thread_id: LangGraph thread ID
    
    **Request Body:**
    - rejection_feedback: Structured RejectionFeedback object with:
        - rejection_category: Type of issue (clinical_safety, documentation_error, etc.)
        - severity: Impact level (critical, high, medium, low)
        - affected_components: Which outputs need re-analysis
        - clinical_rationale: Why the plan was rejected
        - required_corrections: Instructions for AI agents
        - additional_context: Extra clinical data
    
    **Response:**
    - status: "rejection_processed", "escalated", or "max_retries_exceeded"
    - requires_escalation: Boolean indicating if senior physician review needed
    - auto_retry_count: Number of automatic re-analysis attempts
    - next_action: What happens next ("re_analyzing" or "escalated")
    
    **Example:**
    ```bash
    curl -X POST http://localhost:9000/api/v1/reject/550e8400-e29b-41d4-a716-446655440000 \\
      -H "Content-Type: application/json" \\
      -d '{
        "rejection_feedback": {
          "rejection_category": "clinical_safety",
          "severity": "high",
          "affected_components": ["prescriptions"],
          "clinical_rationale": "Patient has Stage 3 CKD. Metformin dose must be reduced.",
          "required_corrections": "Patient eGFR 45. Reduce metformin to 500mg BID max.",
          "rejecting_physician_id": "doc_456"
        }
      }'
    ```
    
    **Workflow:**
    1. Validates rejection feedback structure
    2. Updates state with rejection details
    3. Routes to feedback_processor_node
    4. Determines if escalation needed or re-analysis possible
    5. If re-analysis: runs targeted_reanalysis_node for affected agents only
    6. Returns to aggregator for doctor review
    """
    logger.info(f"[REJECT] Structured rejection received for {thread_id}")

    try:
        if compiled_graph is None:
            raise HTTPException(
                status_code=503,
                detail=ENGINE_NOT_INITIALIZED,
            )

        # Get current state
        current_state = get_graph_state(compiled_graph, thread_id)
        
        # Update state with rejection
        state_dict = current_state.model_dump()
        state_dict["is_rejected"] = True
        state_dict["rejection_feedback"] = rejection.rejection_feedback.model_dump()
        state_dict["rejection_timestamp"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        state_dict["status"] = "rejected"
        
        # Update state in checkpoint
        updated_state = AgentState(**state_dict)
        compiled_graph.update_state(
            {"configurable": {"thread_id": thread_id}},
            updated_state.model_dump(),
        )
        
        logger.info(f"[REJECT] Resuming workflow to feedback_processor for {thread_id}")
        
        # Resume workflow - will route to feedback_processor_node (interrupt point)
        # The feedback_processor will determine escalation or re-analysis
        final_state = resume_graph(compiled_graph, thread_id, updated_state)
        
        logger.info(f"[REJECT] Feedback processing completed with status={final_state.status}")
        
        return {
            "status": "rejection_processed",
            "requires_escalation": final_state.requires_escalation,
            "auto_retry_count": final_state.auto_retry_count,
            "revision_count": final_state.revision_count,
            "next_action": "escalated" if final_state.requires_escalation else "re_analyzing",
            "message": (
                "Critical rejection - escalated to senior physician"
                if final_state.requires_escalation
                else f"Re-analysis complete (attempt {final_state.auto_retry_count}/{final_state.max_auto_retries}). Review updated plan."
            ),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[REJECT] Error: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Error Handlers
# ============================================================================
@app.exception_handler(ValidationError)
async def validation_exception_handler(request, exc):
    """Handle Pydantic validation errors."""
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation error", "errors": str(exc)},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Handle unexpected exceptions."""
    logger.error(f"Unhandled exception: {str(exc)}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# ============================================================================
# Main Entry Point
# ============================================================================
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=os.getenv("ENV", "development") == "development",
    )
