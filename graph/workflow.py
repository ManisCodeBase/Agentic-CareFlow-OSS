"""
LangGraph Workflow Construction - Parallel Agentic Orchestration.

Builds a state machine with:
- Parallel execution of independent agents (Coder, Pharmacist, Comms, Scheduler)
- Human-in-the-loop interruption before executor
- PostgreSQL state persistence for resumption
- Graceful error handling per agent
"""

import logging
import os
from typing import Optional

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres import PostgresSaver

from graph.state import AgentState
from graph.nodes import (
    coder_node,
    pharmacist_node,
    comms_node,
    scheduler_node,
    aggregator_node,
    feedback_processor_node,
    targeted_reanalysis_node,
    executor_node,
)

logger = logging.getLogger(__name__)


# ============================================================================
# Router Functions for Conditional Workflow Routing
# ============================================================================

def route_from_aggregator(state: AgentState) -> str:
    """
    Route from aggregator based on workflow status and approval state.
    
    Decision logic:
    - If critical errors → END (workflow failed)
    - If doctor rejected → feedback_processor (re-analysis path)
    - Otherwise → executor (normal approval path)
    
    Args:
        state: Current AgentState
        
    Returns:
        Next node name or END
    """
    logger.debug(f"[ROUTER] Aggregator routing: status={state.status}, is_rejected={state.is_rejected}")
    
    # Critical failures end the workflow
    if state.status == "failed":
        logger.warning("[ROUTER] Workflow failed, routing to END")
        return "__end__"
    
    # Rejection triggers feedback processing
    if state.is_rejected and state.rejection_feedback:
        logger.info("[ROUTER] Rejection detected, routing to feedback_processor")
        return "feedback_processor"
    
    # Normal approval path
    logger.info("[ROUTER] Normal flow, routing to executor")
    return "executor"


def route_from_feedback_processor(state: AgentState) -> str:
    """
    Route from feedback_processor based on escalation and retry logic.
    
    Decision logic:
    - If requires_escalation → END (senior physician review needed)
    - If max_retries_exceeded → END (circuit breaker activated)
    - Otherwise → targeted_reanalysis (continue re-analysis)
    
    Args:
        state: Current AgentState
        
    Returns:
        Next node name or END
    """
    logger.debug(f"[ROUTER] Feedback processor routing: requires_escalation={state.requires_escalation}, status={state.status}")
    
    # Escalation stops the workflow
    if state.requires_escalation:
        logger.warning("[ROUTER] Escalation required, routing to END")
        return "__end__"
    
    # Max retries exceeded - circuit breaker
    if state.status == "max_retries_exceeded":
        logger.warning("[ROUTER] Max retries exceeded, routing to END")
        return "__end__"
    
    # Continue with targeted re-analysis
    logger.info("[ROUTER] Proceeding to targeted re-analysis")
    return "targeted_reanalysis"


def build_graph(checkpointer):
    """
    Build the LangGraph workflow with PARALLEL agent execution (Option A Design).
    
    **CORRECTED TOPOLOGY:**
    ```
    START
      ↓
    [CODER ∥ PHARMACIST ∥ COMMS ∥ SCHEDULER]  ← All agents run simultaneously!
      ↓
    [AGGREGATOR]  ← Implicit synchronization waits for all agents
      ↓
    ⚠️  HUMAN INTERRUPT (awaiting_approval)
      ↓
    [EXECUTOR]
      ↓
    END
    ```
    
    **Key Architectural Decisions:**
    1. **No Sequential Blocking**: Coder does NOT block Pharmacist, Comms, Scheduler
    2. **True Parallelism**: All 4 agents start immediately from START
    3. **Data Independence**: Each agent has zero dependencies on others:
       - Coder needs: Assessment section (ICD-10 codes)
       - Pharmacist needs: Plan section (medications)
       - Comms needs: Full SOAP (patient narrative)
       - Scheduler needs: Plan section (dates/times)
    4. **Latency Reduction**: ~40-45% faster (max agent time instead of sum)
    5. **Resilience**: Agent failures isolate; one failure doesn't cascade
    
    **Latency Comparison:**
    - Sequential (OLD): 2-3s + 1-2s + 0.5-1s + 0.5-1s = 4-7s total
    - Parallel (NEW): max(2-3s, 1-2s, 0.5-1s, 0.5-1s) = 2-3s total ✅
    
    **Key Features:**
    - All agents (Coder, Pharmacist, Comms, Scheduler) run in parallel
    - Aggregator merges outputs and handles conflicts
    - Interrupt before Executor ensures Human-in-the-Loop
    - PostgreSQL persistence via langgraph-checkpoint-postgres
    - Graceful error handling per agent
    
    Args:
        db_connection_string: PostgreSQL connection string for persistence
        
    Returns:
        Compiled LangGraph workflow with interrupt and checkpointing
    """
    logger.info("[WORKFLOW] Building LangGraph with parallel agents...")

    # Initialize StateGraph with Pydantic AgentState
    workflow = StateGraph(AgentState)

    # =========================================================================
    # 1. Add All Nodes
    # =========================================================================
    workflow.add_node("coder", coder_node)
    workflow.add_node("pharmacist", pharmacist_node)
    workflow.add_node("comms", comms_node)
    workflow.add_node("scheduler", scheduler_node)
    workflow.add_node("aggregator", aggregator_node)
    workflow.add_node("feedback_processor", feedback_processor_node)
    workflow.add_node("targeted_reanalysis", targeted_reanalysis_node)
    workflow.add_node("executor", executor_node)

    logger.debug("[WORKFLOW] Nodes added: coder, pharmacist, comms, scheduler, aggregator, feedback_processor, targeted_reanalysis, executor")

    # =========================================================================
    # 2. Parallel Start from START node
    # =========================================================================
    # Trigger all four agents from START to run in parallel
    workflow.add_edge(START, "coder")
    workflow.add_edge(START, "pharmacist")
    workflow.add_edge(START, "comms")
    workflow.add_edge(START, "scheduler")
    logger.debug("[WORKFLOW] Parallel start: START → coder ∥ pharmacist ∥ comms ∥ scheduler")

    # =========================================================================
    # 3. No Sequential Edges - All agents run independently
    # =========================================================================
    # CRITICAL: Do NOT add coder→pharmacist, coder→comms, coder→scheduler edges
    # Those create sequential dependencies. All agents run in parallel from START.
    # Each agent independently updates the state without waiting for others.
    logger.debug("[WORKFLOW] Parallel execution edges configured")

    # =========================================================================
    # 4. Define Convergence (Fan-In) - All agents → Aggregator
    # =========================================================================
    # Each agent independently reports to aggregator when complete
    # LangGraph's implicit synchronization waits for all inputs before aggregator executes
    workflow.add_edge("coder", "aggregator")
    workflow.add_edge("pharmacist", "aggregator")
    workflow.add_edge("comms", "aggregator")
    workflow.add_edge("scheduler", "aggregator")

    logger.debug("[WORKFLOW] Convergence edges: all 4 agents → aggregator (implicit sync)")

    # =========================================================================
    # 5. Conditional Routing from Aggregator
    # =========================================================================
    # Route based on approval/rejection status
    workflow.add_conditional_edges(
        "aggregator",
        route_from_aggregator,
        {
            "executor": "executor",
            "feedback_processor": "feedback_processor",
            "__end__": END
        }
    )
    logger.debug("[WORKFLOW] Conditional routing: aggregator → (executor | feedback_processor | END)")
    
    # =========================================================================
    # 6. Rejection Flow - Conditional Routing from Feedback Processor
    # =========================================================================
    workflow.add_conditional_edges(
        "feedback_processor",
        route_from_feedback_processor,
        {
            "targeted_reanalysis": "targeted_reanalysis",
            "__end__": END
        }
    )
    logger.debug("[WORKFLOW] Conditional routing: feedback_processor → (targeted_reanalysis | END)")
    
    # =========================================================================
    # 7. Targeted Reanalysis Routes Back to Aggregator
    # =========================================================================
    # After re-analysis, loop back to aggregator for doctor review
    workflow.add_edge("targeted_reanalysis", "aggregator")
    logger.debug("[WORKFLOW] Edge: targeted_reanalysis → aggregator (re-review loop)")

    # =========================================================================
    # 8. Executor to End
    # =========================================================================
    workflow.add_edge("executor", END)
    logger.debug("[WORKFLOW] Edge: executor → END")

    # =========================================================================
    # 9. Configure Persistence (PostgreSQL)
    # =========================================================================
    logger.info("[WORKFLOW] Using provided PostgreSQL checkpointer...")

    # =========================================================================
    # 10. Compile with Human-in-the-Loop Interrupt
    # =========================================================================
    # CRITICAL: Interrupt ONLY before executor to allow doctor review
    # feedback_processor runs automatically and stops via conditional routing
    logger.info("[WORKFLOW] Compiling with interrupt_before=['executor']...")
    compiled_graph = workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["executor"],  # Only pause before execution (approval point)
    )

    logger.info("[WORKFLOW] ✅ Graph compiled successfully with HITL checkpoint")
    return compiled_graph


def get_workflow_mermaid(compiled_graph):
    """
    Generate Mermaid diagram from compiled graph using LangGraph's native visualization.
    
    Args:
        compiled_graph: Compiled LangGraph workflow
        
    Returns:
        Mermaid code as string (graph TD; ... format)
    """
    try:
        mermaid_code = compiled_graph.get_graph().draw_mermaid()
        logger.info("[MERMAID] Generated native Mermaid diagram")
        return mermaid_code
    except Exception as e:
        logger.error(f"[MERMAID] Error generating diagram: {e}")
        return None


def save_workflow_png(compiled_graph, output_path: str = "workflow_diagram.png"):
    """
    Save workflow diagram as PNG image using LangGraph's native visualization.
    
    Simple approach using compiled_graph.get_graph().draw_mermaid_png()
    
    Args:
        compiled_graph: Compiled LangGraph workflow
        output_path: Path to save PNG diagram
        
    Returns:
        Path to saved PNG if successful, None otherwise
    """
    try:
        png_data = compiled_graph.get_graph().draw_mermaid_png()
        
        with open(output_path, "wb") as f:
            f.write(png_data)
        
        logger.info(f"[PNG] Workflow diagram saved to {output_path}")
        return output_path
    except Exception as e:
        logger.error(f"[PNG] Error generating PNG: {e}")
        return None





def invoke_graph(
    compiled_graph,
    initial_state: AgentState,
    thread_id: str,
    timeout: Optional[int] = 30,
) -> AgentState:
    """
    Invoke the compiled graph asynchronously.
    
    Args:
        compiled_graph: The compiled LangGraph workflow
        initial_state: Starting AgentState
        thread_id: Unique thread ID for persistence and resumption
        timeout: Timeout in seconds (default 30)
        
    Returns:
        Final AgentState after workflow execution or interruption
    """
    logger.info(f"[INVOKE] Starting workflow for thread_id={thread_id}")

    config = {"configurable": {"thread_id": thread_id}}

    try:
        # Run graph until interrupt (synchronous invoke avoids async checkpointer requirements)
        final_state = compiled_graph.invoke(
            initial_state.model_dump(),
            config=config,
            timeout=timeout,
        )
        logger.info(f"[INVOKE] Workflow completed/interrupted with status={final_state.get('status')}")
        return AgentState(**final_state)

    except Exception as e:
        import traceback
        logger.error("[INVOKE] Workflow error: %r", e)
        logger.error("[INVOKE] Traceback:\n%s", traceback.format_exc())
        raise


def resume_graph(
    compiled_graph,
    thread_id: str,
    approved_state: Optional[AgentState] = None,
) -> AgentState:
    """
    Resume a paused workflow (typically after human approval).
    
    Args:
        compiled_graph: The compiled LangGraph workflow
        thread_id: Thread ID to resume
        approved_state: Optional updated state with doctor edits
        
    Returns:
        Final AgentState after execution
    """
    logger.info(f"[RESUME] Resuming workflow for thread_id={thread_id}")

    config = {"configurable": {"thread_id": thread_id}}

    try:
        # Update state with doctor edits if provided
        if approved_state:
            logger.debug("[RESUME] Updating state with doctor edits...")
            # Update from aggregator (last node before interrupt)
            compiled_graph.update_state(
                config,
                approved_state.model_dump(),
            )

        # Resume execution - continue past the interrupt
        logger.debug("[RESUME] Invoking to continue execution...")
        # Drain the event stream to ensure executor runs; event payloads may be partial updates
        for event in compiled_graph.stream(None, config=config):
            logger.debug(f"[RESUME] Event: {event}")

        # IMPORTANT: Fetch the full persisted state from the checkpointer
        # Event outputs often contain only diffs (e.g., {'status': 'completed'}),
        # so we must read the complete state snapshot to satisfy AgentState validation.
        state_snapshot = compiled_graph.get_state(config)
        full_state = state_snapshot.values

        logger.info(f"[RESUME] Execution completed with status={full_state.get('status')}")
        return AgentState(**full_state)

    except Exception as e:
        logger.error(f"[RESUME] Resume error: {str(e)}")
        raise


def get_graph_state(compiled_graph, thread_id: str) -> AgentState:
    """
    Retrieve the current state of a paused workflow.
    
    Args:
        compiled_graph: The compiled LangGraph workflow
        thread_id: Thread ID to fetch
        
    Returns:
        Current AgentState
    """
    logger.info(f"[GET_STATE] Fetching state for thread_id={thread_id}")

    config = {"configurable": {"thread_id": thread_id}}

    try:
        # Get state from checkpointer
        state = compiled_graph.get_state(config)
        logger.debug(f"[GET_STATE] State retrieved with values={state.values.keys()}")
        return AgentState(**state.values)

    except Exception as e:
        logger.error(f"[GET_STATE] Error fetching state: {str(e)}")
        raise
