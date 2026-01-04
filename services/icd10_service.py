"""
ICD-10 Code Retrieval Service - Built-in RAG with Semantic Search

Provides ICD-10 diagnosis code matching using semantic similarity.
Includes fallback to hardcoded common codes when external RAG is unavailable.
"""

import logging
import os
from typing import List, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)

# ============================================================================
# Hardcoded Common ICD-10 Codes (Fallback Database)
# ============================================================================
# These are the most common diagnosis codes for testing and fallback
COMMON_ICD10_CODES = {
    "M25.561": {
        "description": "Pain in left knee",
        "category": "Musculoskeletal",
        "keywords": ["knee", "pain", "left", "joint"],
        "specificity": "specific"
    },
    "M25.551": {
        "description": "Pain in right knee",
        "category": "Musculoskeletal",
        "keywords": ["knee", "pain", "right", "joint"],
        "specificity": "specific"
    },
    "M25.5": {
        "description": "Pain in unspecified knee",
        "category": "Musculoskeletal",
        "keywords": ["knee", "pain", "joint"],
        "specificity": "non-specific"
    },
    "M17.11": {
        "description": "Primary osteoarthritis, right knee",
        "category": "Musculoskeletal",
        "keywords": ["osteoarthritis", "knee", "right", "degenerative"],
        "specificity": "specific"
    },
    "M17.12": {
        "description": "Primary osteoarthritis, left knee",
        "category": "Musculoskeletal",
        "keywords": ["osteoarthritis", "knee", "left", "degenerative"],
        "specificity": "specific"
    },
    "M23.001": {
        "description": "Derangement of anterior horn of medial meniscus, right knee",
        "category": "Musculoskeletal",
        "keywords": ["meniscus", "tear", "right", "knee"],
        "specificity": "specific"
    },
    "M23.002": {
        "description": "Derangement of anterior horn of medial meniscus, left knee",
        "category": "Musculoskeletal",
        "keywords": ["meniscus", "tear", "left", "knee"],
        "specificity": "specific"
    },
    "J20.9": {
        "description": "Acute bronchitis, unspecified",
        "category": "Respiratory",
        "keywords": ["bronchitis", "cough", "respiratory"],
        "specificity": "non-specific"
    },
    "J20.0": {
        "description": "Acute bronchitis due to Mycoplasma pneumoniae",
        "category": "Respiratory",
        "keywords": ["bronchitis", "mycoplasma", "pneumoniae"],
        "specificity": "specific"
    },
    "E11.9": {
        "description": "Type 2 diabetes mellitus without complications",
        "category": "Endocrine",
        "keywords": ["diabetes", "type 2", "glucose"],
        "specificity": "non-specific"
    },
    "E11.22": {
        "description": "Type 2 diabetes mellitus with diabetic chronic kidney disease",
        "category": "Endocrine",
        "keywords": ["diabetes", "kidney", "renal"],
        "specificity": "specific"
    },
    "I10": {
        "description": "Essential (primary) hypertension",
        "category": "Cardiovascular",
        "keywords": ["hypertension", "blood pressure", "high"],
        "specificity": "non-specific"
    },
    "I20.0": {
        "description": "Unstable angina",
        "category": "Cardiovascular",
        "keywords": ["angina", "chest pain", "unstable"],
        "specificity": "specific"
    },
    "I25.10": {
        "description": "Atherosclerotic heart disease of native coronary artery without angina",
        "category": "Cardiovascular",
        "keywords": ["heart", "atherosclerotic", "coronary"],
        "specificity": "non-specific"
    },
    "F41.1": {
        "description": "Generalized anxiety disorder",
        "category": "Mental Health",
        "keywords": ["anxiety", "stress", "worry"],
        "specificity": "specific"
    },
    "F32.9": {
        "description": "Major depressive disorder, single episode, unspecified",
        "category": "Mental Health",
        "keywords": ["depression", "mood", "sadness"],
        "specificity": "non-specific"
    },
    "H66.001": {
        "description": "Acute suppurative otitis media without spontaneous rupture of ear drum, right ear",
        "category": "ENT",
        "keywords": ["otitis", "ear", "infection", "right"],
        "specificity": "specific"
    },
    "N39.0": {
        "description": "Urinary tract infection, site not specified",
        "category": "Urinary",
        "keywords": ["urinary", "infection", "uti"],
        "specificity": "non-specific"
    },
    "L89.90": {
        "description": "Pressure ulcer of unspecified site, unspecified stage",
        "category": "Skin",
        "keywords": ["pressure", "ulcer", "wound"],
        "specificity": "non-specific"
    },
}

# ============================================================================
# Semantic Search Implementation
# ============================================================================

def calculate_similarity(text1: str, text2: str) -> float:
    """
    Calculate simple word-overlap based similarity score.
    
    This is a lightweight alternative to embeddings when external RAG is unavailable.
    Better similarity would come from actual embeddings (Chroma, Qdrant, etc.)
    
    Args:
        text1: First text (e.g., clinical assessment)
        text2: Second text (e.g., ICD-10 code description/keywords)
        
    Returns:
        Similarity score between 0.0 and 1.0
    """
    # Normalize to lowercase and split into words
    words1 = set(text1.lower().split())
    words2 = set(text2.lower().split())
    
    if not words1 or not words2:
        return 0.0
    
    # Calculate Jaccard similarity
    intersection = words1.intersection(words2)
    union = words1.union(words2)
    
    similarity = len(intersection) / len(union) if union else 0.0
    return min(1.0, max(0.0, similarity))  # Clamp to [0, 1]


def search_icd10_codes(
    assessment_text: str,
    max_codes: int = 5,
    similarity_threshold: float = 0.1
) -> List[Dict[str, Any]]:
    """
    Search ICD-10 codes by semantic similarity to assessment text.
    
    Uses keyword matching and word overlap as fallback when external RAG unavailable.
    For production, integrate with Chroma, Qdrant, or Pinecone for embeddings-based search.
    
    Args:
        assessment_text: Clinical assessment/diagnosis from SOAP note
        max_codes: Maximum number of codes to return
        similarity_threshold: Minimum similarity score (0.0-1.0)
        
    Returns:
        List of matching ICD-10 codes with scores, sorted by relevance
    """
    logger.debug(f"[ICD10_SERVICE] Searching for codes matching: {assessment_text[:100]}")
    
    matches = []
    assessment_lower = assessment_text.lower()
    
    # Search through all available codes
    for code, code_data in COMMON_ICD10_CODES.items():
        # Combine description and keywords for matching
        searchable_text = f"{code_data['description']} {' '.join(code_data['keywords'])}"
        
        # Calculate similarity
        similarity = calculate_similarity(assessment_text, searchable_text)
        
        # Also check for keyword matches (boost score if keywords match)
        keyword_matches = sum(1 for kw in code_data["keywords"] if kw in assessment_lower)
        keyword_boost = min(0.3, keyword_matches * 0.15)  # Max 0.3 boost
        
        final_score = min(1.0, similarity + keyword_boost)
        
        # Include if above threshold
        if final_score >= similarity_threshold:
            matches.append({
                "code": code,
                "description": code_data["description"],
                "category": code_data["category"],
                "similarity_score": final_score,
                "specificity": code_data["specificity"],
                "keywords_matched": keyword_matches
            })
    
    # Sort by similarity score (descending)
    matches.sort(key=lambda x: x["similarity_score"], reverse=True)
    
    # Return top N codes
    result = matches[:max_codes]
    
    logger.info(f"[ICD10_SERVICE] Found {len(result)} matching codes")
    for item in result:
        logger.debug(f"  - {item['code']}: {item['description']} (score: {item['similarity_score']:.2f})")
    
    return result


# ============================================================================
# External RAG Service Fallback
# ============================================================================

def get_icd10_codes_from_rag(
    assessment_text: str,
    rag_url: str,
    max_codes: int = 5
) -> List[Dict[str, Any]]:
    """
    Try to fetch ICD-10 codes from external RAG service.
    Falls back to built-in semantic search if RAG unavailable.
    
    Args:
        assessment_text: Clinical assessment text
        rag_url: URL to external RAG service
        max_codes: Maximum codes to retrieve
        
    Returns:
        List of ICD-10 codes with similarity scores
    """
    logger.info(f"[ICD10_SERVICE] Attempting RAG service at: {rag_url}")
    
    try:
        import httpx
        
        response = httpx.post(
            rag_url,
            json={"soap_notes": assessment_text, "max_codes": max_codes},
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        
        # Handle various RAG response formats
        if isinstance(data, dict):
            items = data.get("codes") or data.get("results") or []
        else:
            items = data or []
        
        if not items:
            logger.warning("[ICD10_SERVICE] RAG returned empty results, falling back to built-in search")
            return search_icd10_codes(assessment_text, max_codes)
        
        # Normalize RAG response to our format
        normalized = []
        for item in items:
            # Get description - try multiple field names
            description = (
                item.get("long_description") or 
                item.get("short_description") or 
                item.get("description") or 
                item.get("text", "")
            )
            
            # Get similarity/relevance score - try multiple field names
            score = float(
                item.get("relevance_score") or 
                item.get("similarity_score") or 
                item.get("confidence") or 
                item.get("score", 0.0)
            )
            
            # Clamp score to [0, 1] range if needed
            if score > 1.0:
                score = score / 10.0  # Assume score was 0-10 scale
            score = max(0.0, min(1.0, score))
            
            normalized.append({
                "code": item.get("code", ""),
                "description": description,
                "similarity_score": score,
                "category": item.get("category", "Cardiovascular"),  # Default for medical codes
                "specificity": "specific" if item.get("nf_exclusion") else "non-specific"
            })
        
        logger.info(f"[ICD10_SERVICE] ✅ RAG service returned {len(normalized)} codes")
        for code_item in normalized:
            logger.debug(f"  - {code_item['code']}: {code_item['description']} (score: {code_item['similarity_score']:.2%})")
        return normalized
        
    except httpx.ConnectError as e:
        logger.warning(f"[ICD10_SERVICE] Cannot connect to RAG service: {e}")
        logger.info("[ICD10_SERVICE] Falling back to built-in semantic search")
        return search_icd10_codes(assessment_text, max_codes)
    except httpx.TimeoutException as e:
        logger.warning(f"[ICD10_SERVICE] RAG service timeout: {e}")
        logger.info("[ICD10_SERVICE] Falling back to built-in semantic search")
        return search_icd10_codes(assessment_text, max_codes)
    except Exception as e:
        logger.error(f"[ICD10_SERVICE] RAG service error: {e}")
        logger.info("[ICD10_SERVICE] Falling back to built-in semantic search")
        return search_icd10_codes(assessment_text, max_codes)


def get_icd10_codes(
    assessment_text: str,
    max_codes: int = 5,
    use_external_rag: bool = True
) -> List[Dict[str, Any]]:
    """
    Get ICD-10 codes - tries external RAG first, falls back to built-in search.
    
    This is the main entry point for ICD-10 code retrieval.
    
    Args:
        assessment_text: Clinical assessment from SOAP note
        max_codes: Maximum codes to return
        use_external_rag: Whether to try external RAG service first
        
    Returns:
        List of ICD-10 codes with similarity scores
    """
    # Try external RAG service if enabled
    if use_external_rag:
        rag_url = os.getenv("ICD10_RAG_URL", "http://localhost:8000/api/v1/extract")
        
        # Skip if explicitly disabled
        if os.getenv("SKIP_EXTERNAL_CALLS", "").lower() not in ("true", "1", "yes"):
            codes = get_icd10_codes_from_rag(assessment_text, rag_url, max_codes)
            if codes:
                return codes
    
    # Fall back to built-in semantic search
    logger.info("[ICD10_SERVICE] Using built-in semantic search")
    return search_icd10_codes(assessment_text, max_codes)
