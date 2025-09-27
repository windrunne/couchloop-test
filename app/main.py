import asyncio
import json
from contextlib import asynccontextmanager
from typing import Dict, Any
from datetime import datetime
import uvicorn

from fastapi import FastAPI, HTTPException, Depends, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import structlog


class CustomJSONResponse(JSONResponse):
    """Custom JSONResponse that handles datetime serialization."""
    
    def render(self, content: Any) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
            default=self._json_serializer
        ).encode("utf-8")
    
    def _json_serializer(self, obj):
        """Custom JSON serializer for datetime and other objects."""
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif hasattr(obj, 'model_dump'):
            return obj.model_dump()
        elif hasattr(obj, '__dict__'):
            # Handle other objects with __dict__
            return obj.__dict__
        else:
            return str(obj)

from app.config import settings
from app.logging_config import configure_logging, get_logger
from app.models import (
    PromptRequest, SearchRequest, PromptListResponse, 
    SeedPromptsRequest, HealthResponse, ErrorResponse
)
from app.exceptions import RAGServiceException
from app.services.rag_service import rag_service
from app.services.embedding_service import embedding_service
from app.services.vector_store_service import vector_store_service
from app.services.cache_service import cache_service
from app.services.etl_service import etl_service


# Configure logging
configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown."""
    logger.info("Starting RAG Reflection Prompt Service")
    
    try:
        # Initialize services
        await cache_service.initialize()
        await vector_store_service.initialize_index()
        
        logger.info("All services initialized successfully")
        yield
        
    except Exception as e:
        logger.error("Failed to initialize services", error=str(e))
        raise
    
    finally:
        # Cleanup all services
        try:
            await cache_service.close()
            await vector_store_service.close()
            await embedding_service.close()
            logger.info("RAG Reflection Prompt Service shutdown complete")
        except Exception as e:
            logger.error("Error during shutdown", error=str(e))


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="A microservice that serves reflective prompts using RAG (Retrieval-Augmented Generation) with vector embeddings",
    lifespan=lifespan,
    default_response_class=CustomJSONResponse
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(RAGServiceException)
async def rag_service_exception_handler(request: Request, exc: RAGServiceException):
    """Handle RAG service exceptions."""
    logger.error(
        "RAG service exception",
        error=exc.message,
        error_code=exc.error_code,
        details=exc.details,
        path=request.url.path
    )
    
    return CustomJSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error=exc.message,
            detail=exc.details.get("error", "Internal server error"),
            request_id=getattr(request.state, "request_id", None)
        ).model_dump()
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle request validation errors."""
    logger.error("Request validation error", errors=exc.errors(), path=request.url.path)
    
    return CustomJSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(
            error="Validation error",
            detail=str(exc.errors()),
            request_id=getattr(request.state, "request_id", None)
        ).model_dump()
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions."""
    logger.error("Unhandled exception", error=str(exc), path=request.url.path)
    
    return CustomJSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error="Internal server error",
            detail="An unexpected error occurred",
            request_id=getattr(request.state, "request_id", None)
        ).model_dump()
    )


# Middleware for request logging
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests and responses."""
    import uuid
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    
    logger.info(
        "Request started",
        method=request.method,
        path=request.url.path,
        request_id=request_id
    )
    
    response = await call_next(request)
    
    logger.info(
        "Request completed",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        request_id=request_id
    )
    
    return response


# Health check endpoint
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    try:
        # Check all services
        cache_health = await cache_service.health_check()
        vector_health = await vector_store_service.health_check()
        
        services_status = {
            "cache": cache_health.get("status", "unknown"),
            "vector_store": vector_health.get("status", "unknown"),
            "embedding": "healthy"  # OpenAI service is external
        }
        
        overall_status = "healthy" if all(
            status == "healthy" for status in services_status.values()
        ) else "degraded"
        
        return HealthResponse(
            status=overall_status,
            timestamp=datetime.utcnow(),
            version=settings.app_version,
            services=services_status
        )
        
    except Exception as e:
        logger.error("Health check failed", error=str(e))
        return HealthResponse(
            status="unhealthy",
            timestamp=datetime.utcnow(),
            version=settings.app_version,
            services={"error": str(e)}
        )


# Core API endpoints
@app.post("/next-prompt", response_model=PromptListResponse)
async def get_next_prompt(request: PromptRequest):
    """Get the next prompt based on theme and context."""
    logger.info("Next prompt request", theme=request.theme.value if request.theme else "all_themes")
    
    try:
        result = await rag_service.get_next_prompt(request)
        logger.info("Next prompt retrieved successfully", count=len(result.prompts))
        return result
        
    except Exception as e:
        logger.error("Failed to get next prompt", error=str(e))
        raise


@app.post("/search-prompts", response_model=PromptListResponse)
async def search_prompts(request: SearchRequest):
    """Search for prompts using semantic search."""
    logger.info("Search prompts request", query=request.query, theme=request.theme.value if request.theme else None)
    
    try:
        result = await rag_service.search_prompts(request)
        logger.info("Search completed successfully", count=len(result.prompts))
        return result
        
    except Exception as e:
        logger.error("Failed to search prompts", error=str(e))
        raise


@app.post("/seed-prompts", response_model=PromptListResponse)
async def get_seed_prompts(request: SeedPromptsRequest):
    """Get initial seed prompts for a theme."""
    logger.info("Seed prompts request", theme=request.theme.value, count=request.count)
    
    try:
        result = await rag_service.get_seed_prompts(request.theme, request.count)
        logger.info("Seed prompts retrieved successfully", count=len(result.prompts))
        return result
        
    except Exception as e:
        logger.error("Failed to get seed prompts", error=str(e))
        raise


@app.get("/prompts/{prompt_id}", response_model=PromptListResponse)
async def get_prompt_by_id(prompt_id: str):
    """Get a specific prompt by ID."""
    logger.info("Get prompt by ID request", prompt_id=prompt_id)
    
    try:
        prompt = await rag_service.get_prompt_by_id(prompt_id)
        if not prompt:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Prompt with ID {prompt_id} not found"
            )
        
        # Return as list for consistency
        result = PromptListResponse(
            prompts=[prompt],
            total_count=1,
            query_info={"prompt_id": prompt_id}
        )
        
        logger.info("Prompt retrieved successfully", prompt_id=prompt_id)
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get prompt by ID", prompt_id=prompt_id, error=str(e))
        raise


# ETL endpoints
@app.post("/admin/load-prompts")
async def load_prompts_from_data(prompts_data: list):
    """Load prompts from provided data (admin endpoint)."""
    logger.info("Load prompts request", count=len(prompts_data))
    
    try:
        result = await etl_service.process_prompts_from_data(prompts_data)
        logger.info("Prompts loaded successfully", **result)
        return result
        
    except Exception as e:
        logger.error("Failed to load prompts", error=str(e))
        raise


@app.post("/admin/add-prompt")
async def add_single_prompt(prompt_data: dict):
    """Add a single prompt (admin endpoint)."""
    logger.info("Add single prompt request")
    
    try:
        result = await etl_service.add_single_prompt(prompt_data)
        logger.info("Single prompt added successfully", **result)
        return result
        
    except Exception as e:
        logger.error("Failed to add single prompt", error=str(e))
        raise


@app.put("/admin/prompts/{prompt_id}")
async def update_prompt(prompt_id: str, prompt_data: dict):
    """Update an existing prompt (admin endpoint)."""
    logger.info("Update prompt request", prompt_id=prompt_id)
    
    try:
        result = await etl_service.update_prompt(prompt_id, prompt_data)
        logger.info("Prompt updated successfully", **result)
        return result
        
    except Exception as e:
        logger.error("Failed to update prompt", prompt_id=prompt_id, error=str(e))
        raise


@app.delete("/admin/prompts/{prompt_id}")
async def delete_prompt(prompt_id: str):
    """Delete a prompt (admin endpoint)."""
    logger.info("Delete prompt request", prompt_id=prompt_id)
    
    try:
        result = await etl_service.delete_prompt(prompt_id)
        logger.info("Prompt deleted successfully", **result)
        return result
        
    except Exception as e:
        logger.error("Failed to delete prompt", prompt_id=prompt_id, error=str(e))
        raise




@app.get("/stats")
async def get_service_stats():
    """Get service statistics."""
    logger.info("Get service stats request")
    
    try:
        stats = await rag_service.get_service_stats()
        logger.info("Service stats retrieved successfully")
        return stats
        
    except Exception as e:
        logger.error("Failed to get service stats", error=str(e))
        raise


@app.delete("/admin/cache")
async def clear_cache(pattern: str = "*"):
    """Clear cache entries matching a pattern (admin endpoint)."""
    logger.info("Clear cache request", pattern=pattern)
    
    try:
        result = await rag_service.clear_cache_pattern(pattern)
        logger.info("Cache cleared successfully", pattern=pattern, success=result)
        return {
            "success": result,
            "pattern": pattern,
            "message": f"Cache cleared for pattern: {pattern}" if result else f"No cache entries found for pattern: {pattern}"
        }
        
    except Exception as e:
        logger.error("Failed to clear cache", pattern=pattern, error=str(e))
        raise


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "description": "RAG-Backed Reflection Prompt Service",
        "endpoints": {
            "health": "/health",
            "next_prompt": "/next-prompt",
            "search_prompts": "/search-prompts",
            "seed_prompts": "/seed-prompts",
            "get_prompt": "/prompts/{prompt_id}",
            "stats": "/stats"
        }
    }


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )
