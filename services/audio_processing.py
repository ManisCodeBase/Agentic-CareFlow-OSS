"""
Audio Processing Service - Transcription and Medical Note Formatting

This module provides endpoints to replace Azure Functions for:
1. Audio transcription using OpenAI Whisper API
2. Medical note formatting using OpenAI GPT-4o-mini

These endpoints handle the same request/response format as the original Azure Functions.
"""

import os
import logging
import json
import re
from typing import Dict, Any

from fastapi import APIRouter, HTTPException, Request
import requests
from requests_toolbelt.multipart import decoder
from pydantic import BaseModel

# ============================================================================
# Configuration
# ============================================================================
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["audio-processing"])

OPENAI_TRANSCRIBE_URL = 'https://api.openai.com/v1/audio/transcriptions'
OPENAI_CHAT_URL = 'https://api.openai.com/v1/chat/completions'


def _get_openai_key() -> str:
    """Get OpenAI API key from environment (lazy-loaded)."""
    return os.getenv('OPENAI_API_KEY', '')

SYSTEM_PROMPT = """
You are a medical documentation assistant. Format the provided medical transcription into a clear, professional SOAP note format following US medical standards.

SOAP Format:
- SUBJECTIVE (S): Patient's reported symptoms, concerns, and history
- OBJECTIVE (O): Observable findings, vital signs, examination results
- ASSESSMENT (A): Diagnosis or clinical impression
- PLAN (P): Treatment plan, prescriptions, follow-up

Rules:
1. DO NOT modify, add, or remove any medical information
2. Only reorganize existing content into proper sections
3. Use clear section headers with proper formatting
4. Maintain all original details and terminology
5. If information for a section is missing, write "Not documented"
6. Use bullet points for readability within each section
7. Keep the formatting clean and professional

Return only the formatted SOAP note.
"""


# ============================================================================
# Pydantic Models
# ============================================================================
class TranscriptionRequest(BaseModel):
    """Request model for format medical note endpoint."""
    text: str


# ============================================================================
# Helper Functions
# ============================================================================
def _parse_filename_from_content_disposition(cd: str) -> str:
    """Extract filename from Content-Disposition header."""
    m = re.search(r'filename="(?P<name>[^"]+)"', cd)
    return m.group('name') if m else 'recording.m4a'


def _validate_openai_key() -> str:
    """Validate that OpenAI API key is configured and return it."""
    openai_key = _get_openai_key()
    if not openai_key or openai_key.strip().startswith('<'):
        logger.error('Missing or placeholder OPENAI_API_KEY')
        raise HTTPException(
            status_code=500,
            detail='Missing OPENAI_API_KEY - set in environment or .env file'
        )
    return openai_key


# ============================================================================
# Endpoint 1: Transcribe Audio (Speech-to-Text)
# ============================================================================
@router.post("/transcribe")
async def transcribe_audio(request: Request) -> Dict[str, Any]:
    """
    Transcribe audio file using OpenAI Whisper API.
    
    This endpoint replaces the Azure Function for speech-to-text transcription.
    
    **Request:**
    - Content-Type: multipart/form-data
    - Body: Audio file in 'file' field (m4a, mp3, wav, etc.)
    
    **Response:**
    ```json
    {
        "text": "Transcribed medical note content..."
    }
    ```
    
    **Example:**
    ```bash
    curl -X POST http://localhost:8000/api/v1/transcribe \\
      -F "file=@recording.m4a"
    ```
    
    **Errors:**
    - 400: Missing or invalid Content-Type header
    - 400: No file field found in multipart data
    - 500: Missing OpenAI API key
    - 500: OpenAI transcription failed
    - 500: Internal error during processing
    """
    logger.info('speech_to_text function received a request')
    
    try:
        openai_key = _validate_openai_key()
        
        # Get content type from headers
        content_type = request.headers.get('Content-Type') or request.headers.get('content-type')
        if not content_type:
            logger.error('Missing Content-Type header')
            raise HTTPException(
                status_code=400,
                detail='Missing Content-Type header'
            )
        
        # Parse multipart body
        body = await request.body()
        try:
            mp = decoder.MultipartDecoder(body, content_type)
        except Exception as e:
            logger.error(f'Failed to parse multipart data: {e}')
            raise HTTPException(
                status_code=400,
                detail='Failed to parse multipart data'
            )
        
        # Extract file from multipart
        file_part = None
        filename = 'recording.m4a'
        for part in mp.parts:
            cd = part.headers.get(b'Content-Disposition', b'').decode('utf-8', errors='ignore')
            if 'name="file"' in cd or 'filename=' in cd:
                file_part = part
                filename = _parse_filename_from_content_disposition(cd)
                break
        
        if file_part is None:
            logger.error('No file field found in multipart data')
            raise HTTPException(
                status_code=400,
                detail='No file field found in multipart data'
            )
        
        logger.info(f'Processing audio file: {filename}')
        
        # Prepare request to OpenAI Whisper API
        files = {'file': (filename, file_part.content)}
        data = {'model': 'whisper-1'}
        headers = {'Authorization': f'Bearer {openai_key}'}
        
        logger.info('Posting audio to OpenAI transcription endpoint')
        resp = requests.post(
            OPENAI_TRANSCRIBE_URL,
            headers=headers,
            files=files,
            data=data,
            timeout=120
        )
        
        if not resp.ok:
            logger.error(f'OpenAI transcription failed: {resp.status_code} {resp.text}')
            raise HTTPException(
                status_code=500,
                detail=f'Transcription failed: {resp.status_code} - {resp.text}'
            )
        
        # Extract transcription from OpenAI response
        j = resp.json()
        transcription = j.get('text', '')
        
        logger.info(f'Transcription successful, length: {len(transcription)} characters')
        
        return {'text': transcription}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.exception('Exception in speech_to_text')
        raise HTTPException(
            status_code=500,
            detail=f'Internal error: {str(e)}'
        )


# ============================================================================
# Endpoint 2: Format Medical Note (SOAP Formatting)
# ============================================================================
@router.post("/format-medical-note")
async def format_medical_note(request_data: TranscriptionRequest) -> Dict[str, Any]:
    """
    Format transcribed text into a SOAP medical note using GPT-4o-mini.
    
    This endpoint replaces the Azure Function for medical note formatting.
    
    **Request:**
    - Content-Type: application/json
    - Body: `{"text": "Raw transcribed medical note content..."}`
    
    **Response:**
    ```json
    {
        "formattedText": "**SUBJECTIVE:**\n... formatted SOAP note ..."
    }
    ```
    
    **Example:**
    ```bash
    curl -X POST http://localhost:8000/api/v1/format-medical-note \\
      -H "Content-Type: application/json" \\
      -d '{"text": "Patient reports chest pain..."}'
    ```
    
    **Errors:**
    - 400: Missing 'text' field in request body
    - 500: Missing OpenAI API key
    - 500: OpenAI formatting failed
    - 500: Internal error during processing
    
    **Note:**
    If formatting fails, the original text is returned as fallback.
    """
    logger.info('format_medical_note received a request')
    
    try:
        openai_key = _validate_openai_key()
        
        text = request_data.text
        if not text:
            logger.error('Missing text field in request')
            raise HTTPException(
                status_code=400,
                detail='Missing text field in request body'
            )
        
        logger.info(f'Formatting medical note, text length: {len(text)}')
        
        # Prepare request to OpenAI Chat API
        headers = {
            'Authorization': f'Bearer {openai_key}',
            'Content-Type': 'application/json'
        }
        payload = {
            'model': 'gpt-4o-mini',
            'messages': [
                {'role': 'system', 'content': SYSTEM_PROMPT},
                {'role': 'user', 'content': text}
            ],
            'temperature': 0.3,
            'max_tokens': 2000
        }
        
        logger.info('Posting to OpenAI chat completions endpoint')
        resp = requests.post(
            OPENAI_CHAT_URL,
            headers=headers,
            json=payload,
            timeout=120
        )
        
        if not resp.ok:
            logger.error(f'OpenAI formatting failed: {resp.status_code} {resp.text}')
            # Return original text as fallback instead of failing
            logger.warning('Returning original text as fallback due to API error')
            return {'formattedText': text}
        
        # Extract formatted note from OpenAI response
        j = resp.json()
        formatted = None
        try:
            formatted = j['choices'][0]['message']['content']
        except (KeyError, IndexError, TypeError) as e:
            logger.warning(f'Failed to extract message from OpenAI response: {e}')
            formatted = None
        
        result = formatted or text
        logger.info(f'Formatting complete, formatted length: {len(result)} characters')
        
        return {'formattedText': result}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.exception('Exception in format_medical_note')
        logger.warning('Returning original text as fallback due to exception')
        return {'formattedText': request_data.text}
