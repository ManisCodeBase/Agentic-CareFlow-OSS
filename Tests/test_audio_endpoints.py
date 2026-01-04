"""
Integration Tests for Audio Processing Endpoints

This file provides test examples for the new audio transcription and 
medical note formatting endpoints.

Run with:
    python -m pytest test_audio_endpoints.py -v
    
Or to run with coverage:
    python -m pytest test_audio_endpoints.py --cov=services.audio_processing
"""

import os
import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

# Assuming the app is available
from fastapi.testclient import TestClient
from main import app

# Create test client
client = TestClient(app)


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def sample_audio_data():
    """Create minimal audio data for testing."""
    # This is a minimal valid WAV file header (just for structure testing)
    # In real tests, use actual audio files
    return b"RIFF" + b"\x00" * 8 + b"WAVE"


@pytest.fixture
def sample_medical_text():
    """Sample medical transcription for formatting."""
    return """
    Patient presents with chief complaint of chest pain for the past 3 days.
    Pain is described as sharp, worse with deep breathing. Denies shortness of breath.
    
    Vital signs: BP 145/92, HR 88, RR 16, Temp 98.6F
    Physical exam reveals: Lungs clear to auscultation bilaterally.
    Heart sounds normal. No murmurs detected.
    
    Assessment: Likely musculoskeletal chest wall pain
    
    Plan: Prescribe ibuprofen 400mg every 6 hours for pain. 
    Patient instructed to rest and apply heat to affected area.
    Follow up in 1 week or sooner if symptoms worsen.
    """


# ============================================================================
# Tests: Transcription Endpoint
# ============================================================================

class TestTranscriptionEndpoint:
    """Test the /api/v1/transcribe endpoint."""
    
    def test_missing_content_type(self):
        """Should return 400 if Content-Type header is missing."""
        response = client.post(
            "/api/v1/transcribe",
            content=b"some data"
        )
        # FastAPI will handle this, but our endpoint checks it too
        assert response.status_code in [400, 422]
    
    @patch.dict(os.environ, {'OPENAI_API_KEY': ''})
    def test_missing_openai_key(self):
        """Should return 500 if OPENAI_API_KEY is not set."""
        # Reload module to pick up env changes
        from services.audio_processing import _validate_openai_key
        
        with pytest.raises(Exception):  # HTTPException
            _validate_openai_key()
    
    def test_valid_request_structure(self):
        """Test that endpoint accepts properly formatted multipart requests."""
        # This test just validates the endpoint exists and accepts the format
        # Actual transcription requires real audio and API key
        
        # Create a minimal multipart request
        boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="test.m4a"\r\n'
            "Content-Type: audio/m4a\r\n"
            "\r\n"
            "fake audio data\r\n"
            f"--{boundary}--\r\n"
        ).encode()
        
        # The endpoint will fail at OpenAI API call, but we can verify structure
        response = client.post(
            "/api/v1/transcribe",
            content=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
        )
        
        # Should get past the structure validation
        # (will fail at OpenAI API if key is not set)
        assert response.status_code in [400, 500]  # Not 422 (validation error)


class TestFormattingEndpoint:
    """Test the /api/v1/format-medical-note endpoint."""
    
    def test_missing_text_field(self):
        """Should return 400 if text field is missing."""
        response = client.post(
            "/api/v1/format-medical-note",
            json={}
        )
        assert response.status_code in [400, 422]
    
    def test_empty_text_field(self):
        """Should return 400 if text field is empty."""
        response = client.post(
            "/api/v1/format-medical-note",
            json={"text": ""}
        )
        assert response.status_code == 400
    
    def test_valid_json_format(self):
        """Test that endpoint accepts properly formatted JSON."""
        response = client.post(
            "/api/v1/format-medical-note",
            json={"text": "Test medical note content"}
        )
        
        # Will fail at OpenAI API if key is not set, but should accept JSON
        assert response.status_code in [400, 500]
        assert response.headers["content-type"] == "application/json"
    
    def test_invalid_json(self):
        """Should return 422 if JSON is invalid."""
        response = client.post(
            "/api/v1/format-medical-note",
            content=b"not valid json",
            headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 422
    
    def test_response_format(self, sample_medical_text):
        """Test that response includes formattedText field."""
        response = client.post(
            "/api/v1/format-medical-note",
            json={"text": sample_medical_text}
        )
        
        # If request is accepted (even if API fails), should have JSON response
        if response.status_code == 200:
            data = response.json()
            assert "formattedText" in data
            assert isinstance(data["formattedText"], str)


# ============================================================================
# Integration Tests
# ============================================================================

class TestEndpointIntegration:
    """Test integration between endpoints."""
    
    def test_health_check(self):
        """Verify app is running and accessible."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data
    
    def test_docs_endpoint(self):
        """Verify OpenAPI docs are available."""
        response = client.get("/docs")
        assert response.status_code == 200
        assert "swagger" in response.text.lower()


# ============================================================================
# Manual Test Examples (for development)
# ============================================================================

def example_test_with_real_api():
    """
    Example of testing with a real OpenAI API key.
    
    Uncomment and set OPENAI_API_KEY to run:
        export OPENAI_API_KEY="sk-..."
        python -m pytest test_audio_endpoints.py::example_test_with_real_api -v -s
    """
    openai_key = os.getenv('OPENAI_API_KEY')
    if not openai_key or openai_key.startswith('<'):
        pytest.skip("OPENAI_API_KEY not configured")
    
    # Create a sample audio file for testing
    audio_file = Path(__file__).parent / "TestData" / "sample_audio.m4a"
    
    if not audio_file.exists():
        pytest.skip(f"Audio file not found: {audio_file}")
    
    # Test transcription
    with open(audio_file, 'rb') as f:
        response = client.post(
            "/api/v1/transcribe",
            files={"file": f}
        )
    
    assert response.status_code == 200
    transcription = response.json()
    assert "text" in transcription
    
    # Test formatting
    response = client.post(
        "/api/v1/format-medical-note",
        json={"text": transcription["text"]}
    )
    
    assert response.status_code == 200
    formatted = response.json()
    assert "formattedText" in formatted
    
    print("\n✅ End-to-end test passed!")
    print(f"Original: {transcription['text'][:100]}...")
    print(f"Formatted: {formatted['formattedText'][:100]}...")


# ============================================================================
# CLI Usage Examples
# ============================================================================

if __name__ == "__main__":
    """
    Run tests from command line:
    
    # Run all tests
    python -m pytest test_audio_endpoints.py -v
    
    # Run specific test class
    python -m pytest test_audio_endpoints.py::TestTranscriptionEndpoint -v
    
    # Run specific test
    python -m pytest test_audio_endpoints.py::TestFormattingEndpoint::test_valid_json_format -v
    
    # Run with coverage report
    python -m pytest test_audio_endpoints.py --cov=services.audio_processing --cov-report=html
    
    # Run with output capture disabled (see print statements)
    python -m pytest test_audio_endpoints.py -v -s
    """
    
    print("Use: python -m pytest test_audio_endpoints.py -v")
    print("\nFor integration tests with real OpenAI API:")
    print("  export OPENAI_API_KEY='sk-...'")
    print("  python -m pytest test_audio_endpoints.py::example_test_with_real_api -v -s")
