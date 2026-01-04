"""
Test ICD-10 Service Implementation

Quick test to verify that ICD-10 codes are being retrieved correctly.
Run this script to validate the fix before pushing to production.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from services.icd10_service import get_icd10_codes, search_icd10_codes, COMMON_ICD10_CODES


def test_simple_search():
    """Test basic keyword search"""
    print("\n" + "="*80)
    print("TEST 1: Simple Knee Pain Search")
    print("="*80)
    
    assessment = "Patient reports left knee pain with swelling and limited ROM"
    codes = search_icd10_codes(assessment, max_codes=3)
    
    print(f"\nAssessment: {assessment}")
    print(f"\nFound {len(codes)} codes:")
    for code in codes:
        print(f"  ✓ {code['code']} - {code['description']}")
        print(f"    Similarity: {code['similarity_score']:.2%} | Category: {code['category']}")
    
    assert len(codes) > 0, "Should find at least one code"
    assert codes[0]['code'] in ['M25.561', 'M25.551', 'M25.5'], "Should match knee pain codes"
    print("\n✅ PASSED")


def test_diabetes_codes():
    """Test diabetes-related search"""
    print("\n" + "="*80)
    print("TEST 2: Diabetes with Kidney Disease")
    print("="*80)
    
    assessment = "Type 2 diabetes mellitus with chronic kidney disease stage 3"
    codes = search_icd10_codes(assessment, max_codes=3)
    
    print(f"\nAssessment: {assessment}")
    print(f"\nFound {len(codes)} codes:")
    for code in codes:
        print(f"  ✓ {code['code']} - {code['description']}")
        print(f"    Similarity: {code['similarity_score']:.2%}")
    
    assert len(codes) > 0, "Should find diabetes codes"
    print("\n✅ PASSED")


def test_respiratory_codes():
    """Test respiratory system search"""
    print("\n" + "="*80)
    print("TEST 3: Acute Bronchitis")
    print("="*80)
    
    assessment = "Acute bronchitis with persistent cough and fever"
    codes = search_icd10_codes(assessment, max_codes=3)
    
    print(f"\nAssessment: {assessment}")
    print(f"\nFound {len(codes)} codes:")
    for code in codes:
        print(f"  ✓ {code['code']} - {code['description']}")
        print(f"    Similarity: {code['similarity_score']:.2%}")
    
    assert len(codes) > 0, "Should find respiratory codes"
    print("\n✅ PASSED")


def test_external_rag_fallback():
    """Test that external RAG falls back gracefully"""
    print("\n" + "="*80)
    print("TEST 4: External RAG Fallback (Non-existent Service)")
    print("="*80)
    
    assessment = "Patient with hypertension and chest pain"
    codes = get_icd10_codes(
        assessment,
        max_codes=3,
        use_external_rag=True  # Will try to connect, then fall back
    )
    
    print(f"\nAssessment: {assessment}")
    print(f"External RAG: http://localhost:8000/api/v1/extract (will fail)")
    print(f"Fallback: Built-in semantic search")
    print(f"\nFound {len(codes)} codes:")
    for code in codes:
        print(f"  ✓ {code['code']} - {code['description']}")
        print(f"    Similarity: {code['similarity_score']:.2%}")
    
    assert len(codes) > 0, "Should fall back to built-in search"
    print("\n✅ PASSED - Fallback working correctly!")


def test_real_world_soap():
    """Test with realistic SOAP note"""
    print("\n" + "="*80)
    print("TEST 5: Real-World SOAP Note (From TestData)")
    print("="*80)
    
    assessment = """
    45-year-old female with left knee pain for 3 weeks. Positive McMurray test 
    suggests possible meniscal tear. Limited range of motion (90 degrees). 
    No signs of infection. Differential includes patellofemoral pain and early OA.
    """
    
    codes = get_icd10_codes(assessment, max_codes=5)
    
    print(f"\nAssessment (truncated): {assessment.split(chr(10))[0]}")
    print(f"\nFound {len(codes)} codes:")
    for i, code in enumerate(codes, 1):
        print(f"  {i}. {code['code']} - {code['description']}")
        print(f"     Similarity: {code['similarity_score']:.2%} | Type: {code['specificity']}")
    
    assert len(codes) > 0, "Should find codes for realistic assessment"
    print("\n✅ PASSED")


def test_database_completeness():
    """Verify built-in ICD-10 database"""
    print("\n" + "="*80)
    print("TEST 6: Built-in ICD-10 Database")
    print("="*80)
    
    print(f"\nTotal codes in built-in database: {len(COMMON_ICD10_CODES)}")
    
    # Show categories
    categories = {}
    for code_data in COMMON_ICD10_CODES.values():
        cat = code_data.get('category', 'Unknown')
        categories[cat] = categories.get(cat, 0) + 1
    
    print("\nCodes by category:")
    for cat, count in sorted(categories.items()):
        print(f"  • {cat}: {count} codes")
    
    print(f"\nSample codes:")
    for i, (code, data) in enumerate(list(COMMON_ICD10_CODES.items())[:3]):
        print(f"  {code}: {data['description']}")
    
    assert len(COMMON_ICD10_CODES) >= 15, "Should have at least 15 common codes"
    print("\n✅ PASSED")


def main():
    """Run all tests"""
    print("\n" + "╔" + "="*78 + "╗")
    print("║" + " "*78 + "║")
    print("║" + "ICD-10 SERVICE TEST SUITE".center(78) + "║")
    print("║" + " "*78 + "║")
    print("╚" + "="*78 + "╝")
    
    tests = [
        test_database_completeness,
        test_simple_search,
        test_diabetes_codes,
        test_respiratory_codes,
        test_external_rag_fallback,
        test_real_world_soap,
    ]
    
    passed = 0
    failed = 0
    
    for test_func in tests:
        try:
            test_func()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"\n❌ FAILED: {str(e)}")
            import traceback
            traceback.print_exc()
    
    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    print(f"✅ Passed: {passed}")
    print(f"❌ Failed: {failed}")
    print(f"📊 Total:  {passed + failed}")
    print("="*80)
    
    if failed == 0:
        print("\n🎉 ALL TESTS PASSED! ICD-10 service is working correctly.\n")
        return 0
    else:
        print(f"\n⚠️  {failed} test(s) failed.\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
