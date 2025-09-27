
import re
import hashlib
from typing import Any, Dict, List, Optional
from datetime import datetime
import uuid


def generate_prompt_id(text: str, theme: str) -> str:
    """Generate a unique prompt ID based on text and theme."""
    # Create a hash of the text and theme
    content = f"{text}:{theme}"
    hash_object = hashlib.md5(content.encode())
    return f"prompt_{hash_object.hexdigest()[:8]}"


def validate_prompt_text(text: str) -> bool:
    """Validate prompt text format and content."""
    if not text or not isinstance(text, str):
        return False
    
    # Check minimum and maximum length
    if len(text.strip()) < 10 or len(text) > 2000:
        return False
    
    # Check for basic content quality
    if len(text.split()) < 3: 
        return False
    
    return True


def sanitize_text(text: str) -> str:
    """Sanitize text input."""
    if not text:
        return ""
    
    # Remove excessive whitespace
    text = re.sub(r'\s+', ' ', text.strip())
    
    # Remove potentially harmful characters (basic sanitization)
    text = re.sub(r'[<>"\']', '', text)
    
    return text


def format_timestamp(timestamp: Optional[datetime] = None) -> str:
    """Format timestamp for consistent use."""
    if timestamp is None:
        timestamp = datetime.utcnow()
    return timestamp.isoformat() + "Z"


def parse_timestamp(timestamp_str: str) -> datetime:
    """Parse timestamp string to datetime object."""
    try:
        if timestamp_str.endswith('Z'):
            timestamp_str = timestamp_str[:-1]
        return datetime.fromisoformat(timestamp_str)
    except ValueError:
        return datetime.utcnow()


def calculate_text_complexity(text: str) -> str:
    """Calculate text complexity level."""
    word_count = len(text.split())
    sentence_count = len(re.findall(r'[.!?]+', text))
    
    if word_count < 20 and sentence_count <= 2:
        return "beginner"
    elif word_count < 50 and sentence_count <= 4:
        return "intermediate"
    else:
        return "advanced"


def estimate_reading_time(text: str, words_per_minute: int = 200) -> int:
    """Estimate reading time in minutes."""
    word_count = len(text.split())
    return max(1, round(word_count / words_per_minute))


def create_request_id() -> str:
    """Create a unique request ID."""
    return str(uuid.uuid4())


def format_error_response(error: str, details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Format error response consistently."""
    response = {
        "error": error,
        "timestamp": format_timestamp(),
        "request_id": create_request_id()
    }
    
    if details:
        response["details"] = details
    
    return response


def normalize_similarity_score(score: float) -> float:
    """Normalize similarity score to 0-1 range."""
    return max(0.0, min(1.0, score))


def create_cache_key(*parts: str) -> str:
    """Create a cache key from multiple parts."""
    return ":".join(str(part) for part in parts if part is not None)


def truncate_text(text: str, max_length: int = 100) -> str:
    """Truncate text to maximum length with ellipsis."""
    if len(text) <= max_length:
        return text
    return text[:max_length - 3] + "..."