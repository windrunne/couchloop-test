
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


class PromptTheme(str, Enum):
    """Available prompt themes."""
    CREATIVITY = "creativity"
    MOTIVATION = "motivation"
    MINDFULNESS = "mindfulness"
    SELF_REFLECTION = "self_reflection"
    GOAL_SETTING = "goal_setting"
    STRESS_MANAGEMENT = "stress_management"
    PERSONAL_GROWTH = "personal_growth"
    RELATIONSHIPS = "relationships"
    CAREER = "career"
    HEALTH = "health"


class PromptRequest(BaseModel):
    """Request model for prompt retrieval."""
    theme: Optional[PromptTheme] = None
    previous_prompt_id: Optional[str] = None
    context: Optional[str] = None
    max_results: Optional[int] = Field(default=5, ge=1, le=20)


class SearchRequest(BaseModel):
    """Request model for prompt search."""
    query: str = Field(..., min_length=1, max_length=500)
    theme: Optional[PromptTheme] = None
    max_results: Optional[int] = Field(default=10, ge=1, le=50)


class PromptResponse(BaseModel):
    """Response model for a single prompt."""
    id: str
    text: str
    theme: PromptTheme
    metadata: Dict[str, Any] = Field(default_factory=dict)
    similarity_score: Optional[float] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class PromptListResponse(BaseModel):
    """Response model for multiple prompts."""
    prompts: List[PromptResponse]
    total_count: int
    query_info: Dict[str, Any] = Field(default_factory=dict)


class SeedPromptsRequest(BaseModel):
    """Request model for seed prompts."""
    theme: PromptTheme
    count: Optional[int] = Field(default=5, ge=1, le=20)


class PromptMetadata(BaseModel):
    """Metadata for prompt indexing."""
    prompt_id: str
    theme: PromptTheme
    text: str
    tags: List[str] = Field(default_factory=list)
    difficulty_level: Optional[str] = None
    estimated_duration: Optional[int] = None  # in minutes
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)




class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    timestamp: datetime
    version: str
    services: Dict[str, str]
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    request_id: Optional[str] = None
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
