"""
End-to-End Test: ICD-10 Integration with Coder Agent

This test verifies that the Coder Agent now correctly returns ICD-10 codes
when processing a SOAP note through the workflow.
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from graph.state import AgentState
from graph.nodes import coder_node
from schemas.medical import SOAPNote, PatientContext


def test_coder_agent_with_knee_pain():
    """Test Coder Agent with a knee pain consultation"""
    print("\n" + "="*80)
    print("E2E TEST 1: Coder Agent - Knee Pain Diagnosis")
    print("="*80)
    
    # Create a realistic SOAP note
    soap = SOAPNote(
        subjective="45-year-old female presents with left knee pain for 3 weeks. Pain is sharp and stabbing, worse with walking and climbing stairs. Denies recent trauma.",
        objective="BP 120/80 mmHg, HR 78 bpm. Left knee exam shows mild swelling. Palpation tender over medial joint line. McMurray test positive.",
        assessment="Left knee pain with positive McMurray test suggests acute meniscal tear. Differential includes ligament sprain and patellofemoral pain.",
        plan="NSAIDs for pain management. Ice therapy. Referral to orthopedic physiotherapy. Follow-up in 2 weeks."
    )
    
    # Create state
    state = AgentState(
        consultation_id="test-001",
        thread_id="test-001",
        patient_id="pat-123",
        doctor_id="doc-456",
        soap_note=soap
    )
    
    # Run coder node
    result = coder_node(state)
    
    # Verify results
    codes = result.get("icd10_codes", [])
    error = result.get("coder_error")
    
    print(f"\nSOAP Assessment:\n  {soap.assessment}")
    print(f"\nResults:")
    print(f"  Codes found: {len(codes)}")
    print(f"  Error: {error or 'None'}")
    
    if codes:
        print(f"\nDiagnosis Codes:")
        for code in codes:
            code_str = code.code if hasattr(code, 'code') else code.get('code', 'N/A')
            desc = code.description if hasattr(code, 'description') else code.get('description', 'N/A')
            score = code.similarity_score if hasattr(code, 'similarity_score') else code.get('similarity_score', 0)
            print(f"  - {code_str}: {desc}")
            print(f"    Similarity: {score:.1%}")
    
    # Assertions
    assert len(codes) > 0, "ERROR: No ICD-10 codes returned!"
    assert not error, f"ERROR: {error}"
    print("\n[PASSED] Coder Agent returning ICD-10 codes correctly!")
    return codes


def test_coder_agent_with_diabetes():
    """Test Coder Agent with diabetes consultation"""
    print("\n" + "="*80)
    print("E2E TEST 2: Coder Agent - Diabetes with Kidney Disease")
    print("="*80)
    
    soap = SOAPNote(
        subjective="58-year-old male with type 2 diabetes for 8 years. Recent lab work shows elevated creatinine and reduced eGFR. Reports mild fatigue.",
        objective="BP 138/88 mmHg, HR 82 bpm. Weight 92kg. No edema. Labs: Glucose 156 mg/dL, Creatinine 1.8 mg/dL, eGFR 45 mL/min.",
        assessment="Type 2 diabetes mellitus with stage 3 chronic kidney disease. Patient needs medication adjustment and closer monitoring.",
        plan="Reduce metformin dose due to renal impairment. Start ACE inhibitor for nephroprotection. Monthly labs. Endocrinology referral."
    )
    
    state = AgentState(
        consultation_id="test-002",
        thread_id="test-002",
        patient_id="pat-124",
        doctor_id="doc-456",
        soap_note=soap
    )
    
    result = coder_node(state)
    codes = result.get("icd10_codes", [])
    
    print(f"\nSOAP Assessment:\n  {soap.assessment}")
    print(f"\nResults:")
    print(f"  Codes found: {len(codes)}")
    
    if codes:
        print(f"\nDiagnosis Codes:")
        for code in codes:
            code_str = code.code if hasattr(code, 'code') else code.get('code', 'N/A')
            desc = code.description if hasattr(code, 'description') else code.get('description', 'N/A')
            print(f"  - {code_str}: {desc}")
    
    assert len(codes) > 0, "ERROR: No ICD-10 codes returned!"
    print("\n[PASSED] Diabetes case handled correctly!")
    return codes


def test_coder_agent_respiratory():
    """Test Coder Agent with respiratory condition"""
    print("\n" + "="*80)
    print("E2E TEST 3: Coder Agent - Acute Respiratory Infection")
    print("="*80)
    
    soap = SOAPNote(
        subjective="28-year-old patient presents with persistent cough for 5 days. Productive cough with clear sputum. Fever up to 38.5C. Reports fatigue.",
        objective="BP 118/76 mmHg, HR 88 bpm, Temp 37.8C, RR 18/min. Lung exam: Clear to auscultation bilaterally. No wheezing.",
        assessment="Acute bronchitis with viral prodrome. No evidence of pneumonia. Cough likely viral in origin.",
        plan="Supportive care with rest and fluids. Monitor temperature. Cough suppressant as needed. Return if symptoms worsen or fever persists >3 days."
    )
    
    state = AgentState(
        consultation_id="test-003",
        thread_id="test-003",
        patient_id="pat-125",
        doctor_id="doc-456",
        soap_note=soap
    )
    
    result = coder_node(state)
    codes = result.get("icd10_codes", [])
    
    print(f"\nSOAP Assessment:\n  {soap.assessment}")
    print(f"\nResults:")
    print(f"  Codes found: {len(codes)}")
    
    if codes:
        print(f"\nDiagnosis Codes:")
        for code in codes:
            code_str = code.code if hasattr(code, 'code') else code.get('code', 'N/A')
            desc = code.description if hasattr(code, 'description') else code.get('description', 'N/A')
            print(f"  - {code_str}: {desc}")
    
    assert len(codes) > 0, "ERROR: No ICD-10 codes returned!"
    print("\n[PASSED] Respiratory case handled correctly!")
    return codes


def main():
    """Run all E2E tests"""
    print("\n" + "="*80)
    print("CODER AGENT END-TO-END TEST")
    print("ICD-10 Integration Verification")
    print("="*80)
    
    tests = [
        test_coder_agent_with_knee_pain,
        test_coder_agent_with_diabetes,
        test_coder_agent_respiratory,
    ]
    
    passed = 0
    failed = 0
    all_codes = []
    
    for test_func in tests:
        try:
            codes = test_func()
            all_codes.extend(codes)
            passed += 1
        except Exception as e:
            failed += 1
            print(f"\n[FAILED] {str(e)}")
            import traceback
            traceback.print_exc()
    
    # Summary
    print("\n" + "="*80)
    print("SUMMARY - E2E TEST RESULTS")
    print("="*80)
    print(f"PASSED: {passed}/3")
    print(f"FAILED: {failed}/3")
    print(f"Total ICD-10 codes retrieved: {len(all_codes)}")
    
    if passed == 3:
        print("\n" + "SUCCESS! ALL TESTS PASSED!")
        print("Coder Agent is now correctly returning ICD-10 codes!")
        return 0
    else:
        print(f"\n{failed} test(s) failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
