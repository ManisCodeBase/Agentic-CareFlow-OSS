"""
Test script to validate the rejection flow implementation.
Run this after starting the FastAPI server to verify rejection handling.
"""

import json
from schemas.medical import RejectionFeedback, RejectionRequest
from graph.state import AgentState
from graph.nodes import feedback_processor_node, targeted_reanalysis_node


def test_rejection_feedback_schema():
    """Test that RejectionFeedback schema validates correctly."""
    print("Testing RejectionFeedback schema...")
    
    feedback = RejectionFeedback(
        rejection_category="clinical_safety",
        severity="high",
        affected_components=["prescriptions", "patient_communications"],
        clinical_rationale="Patient has Stage 3 CKD. Metformin dose must be reduced to avoid lactic acidosis risk.",
        required_corrections="Patient eGFR 45 ml/min. Reduce metformin to 500mg BID max.",
        additional_context={"eGFR": "45", "creatinine": "1.8"},
        rejecting_physician_id="doc_123"
    )
    
    assert feedback.rejection_category == "clinical_safety"
    assert feedback.severity == "high"
    assert len(feedback.affected_components) == 2
    assert "prescriptions" in feedback.affected_components
    
    print("✅ RejectionFeedback schema validation passed")
    return feedback


def test_rejection_request_schema():
    """Test that RejectionRequest wraps feedback correctly."""
    print("\nTesting RejectionRequest schema...")
    
    feedback = test_rejection_feedback_schema()
    request = RejectionRequest(rejection_feedback=feedback)
    
    assert request.rejection_feedback.severity == "high"
    print("✅ RejectionRequest schema validation passed")
    return request


def test_agent_state_rejection_fields():
    """Test that AgentState contains all new rejection fields."""
    print("\nTesting AgentState rejection fields...")
    
    from schemas.medical import SOAPNote, PatientContext
    
    state = AgentState(
        consultation_id="test-123",
        thread_id="thread-456",
        patient_id="patient-789",
        doctor_id="doc-001",
        soap_note=SOAPNote(
            subjective="Patient reports knee pain",
            objective="Swelling observed",
            assessment="Knee injury",
            plan="Rest and NSAIDs"
        ),
        patient_context=PatientContext(
            patient_id="patient-789",
            full_name="Test Patient",
            email="test@example.com",
            phone="+1234567890"
        )
    )
    
    # Check new fields exist with defaults
    assert hasattr(state, 'revision_history')
    assert hasattr(state, 'auto_retry_count')
    assert hasattr(state, 'max_auto_retries')
    assert hasattr(state, 'requires_escalation')
    assert hasattr(state, 'agents_to_rerun')
    
    assert state.auto_retry_count == 0
    assert state.max_auto_retries == 2
    assert state.requires_escalation == False
    assert state.agents_to_rerun == []
    
    print("✅ AgentState rejection fields validation passed")
    return state


def test_feedback_processor_logic():
    """Test feedback processor node logic."""
    print("\nTesting feedback_processor_node logic...")
    
    from schemas.medical import SOAPNote, PatientContext
    
    feedback = RejectionFeedback(
        rejection_category="clinical_safety",
        severity="high",
        affected_components=["prescriptions"],
        clinical_rationale="Dosage too high for patient weight",
        required_corrections="Reduce dosage by 50%",
        rejecting_physician_id="doc_123"
    )
    
    state = AgentState(
        consultation_id="test-123",
        thread_id="thread-456",
        patient_id="patient-789",
        doctor_id="doc-001",
        soap_note=SOAPNote(
            subjective="Patient reports knee pain",
            objective="Swelling observed",
            assessment="Knee injury",
            plan="Rest and NSAIDs"
        ),
        patient_context=PatientContext(
            patient_id="patient-789",
            full_name="Test Patient",
            email="test@example.com",
            phone="+1234567890"
        ),
        rejection_feedback=feedback
    )
    
    # Process feedback
    result = feedback_processor_node(state)
    
    # Verify routing decision
    assert result['status'] == 're_analyzing'
    assert 'agents_to_rerun' in result
    assert 'pharmacist' in result['agents_to_rerun']
    assert result['auto_retry_count'] == 1
    assert result['revision_count'] == 1
    
    print("✅ Feedback processor logic validation passed")
    print(f"   - Agents to rerun: {result['agents_to_rerun']}")
    print(f"   - Status: {result['status']}")


def test_critical_rejection_escalation():
    """Test that critical rejections trigger escalation."""
    print("\nTesting critical rejection escalation...")
    
    from schemas.medical import SOAPNote, PatientContext
    
    feedback = RejectionFeedback(
        rejection_category="clinical_safety",
        severity="critical",  # CRITICAL severity
        affected_components=["prescriptions"],
        clinical_rationale="Life-threatening drug interaction detected",
        rejecting_physician_id="doc_123"
    )
    
    state = AgentState(
        consultation_id="test-123",
        thread_id="thread-456",
        patient_id="patient-789",
        doctor_id="doc-001",
        soap_note=SOAPNote(
            subjective="Patient reports knee pain",
            objective="Swelling observed",
            assessment="Knee injury",
            plan="Rest and NSAIDs"
        ),
        patient_context=PatientContext(
            patient_id="patient-789",
            full_name="Test Patient",
            email="test@example.com",
            phone="+1234567890"
        ),
        rejection_feedback=feedback
    )
    
    result = feedback_processor_node(state)
    
    # Verify escalation
    assert result['requires_escalation'] == True
    assert result['status'] == 'escalated'
    
    print("✅ Critical rejection escalation validation passed")
    print("   - Status: escalated (no auto-retry)")


def test_max_retries_limit():
    """Test that max retries triggers escalation."""
    print("\nTesting max retries limit...")
    
    from schemas.medical import SOAPNote, PatientContext
    
    feedback = RejectionFeedback(
        rejection_category="documentation_error",
        severity="medium",
        affected_components=["icd10_codes"],
        clinical_rationale="Codes need more specificity",
        rejecting_physician_id="doc_123"
    )
    
    state = AgentState(
        consultation_id="test-123",
        thread_id="thread-456",
        patient_id="patient-789",
        doctor_id="doc-001",
        soap_note=SOAPNote(
            subjective="Patient reports knee pain",
            objective="Swelling observed",
            assessment="Knee injury",
            plan="Rest and NSAIDs"
        ),
        patient_context=PatientContext(
            patient_id="patient-789",
            full_name="Test Patient",
            email="test@example.com",
            phone="+1234567890"
        ),
        rejection_feedback=feedback,
        auto_retry_count=2,  # Already at max (default max_auto_retries = 2)
        max_auto_retries=2
    )
    
    result = feedback_processor_node(state)
    
    # Verify max retries escalation
    assert result['requires_escalation'] == True
    assert result['status'] == 'max_retries_exceeded'
    
    print("✅ Max retries limit validation passed")
    print("   - Status: max_retries_exceeded")


if __name__ == "__main__":
    print("=" * 60)
    print("CareFlow Rejection Flow - Validation Tests")
    print("=" * 60)
    
    try:
        test_rejection_feedback_schema()
        test_rejection_request_schema()
        test_agent_state_rejection_fields()
        test_feedback_processor_logic()
        test_critical_rejection_escalation()
        test_max_retries_limit()
        
        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED - Rejection flow is properly implemented")
        print("=" * 60)
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
