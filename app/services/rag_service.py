from typing import List, Dict, Any, Optional, Tuple
import asyncio
from datetime import datetime

from app.config import settings
from app.logging_config import LoggingMixin
from app.exceptions import RAGServiceException, PromptNotFoundError
from app.models import (
    PromptRequest, SearchRequest, PromptResponse, PromptListResponse, 
    PromptTheme, PromptMetadata
)
from app.services.embedding_service import embedding_service
from app.services.vector_store_service import vector_store_service
from app.services.cache_service import cache_service


class RAGService(LoggingMixin):
    """Service for RAG-based prompt retrieval and generation."""
    
    def __init__(self):
        """Initialize the RAG service."""
        self.similarity_threshold = settings.similarity_threshold
        self.top_k_results = settings.top_k_results
        self.log_info("RAG service initialized")
    
    async def get_next_prompt(self, request: PromptRequest) -> PromptListResponse:
        """Get the next prompt based on theme and context."""
        try:
            self.log_info(
                "Getting next prompt",
                theme=request.theme.value if request.theme else "all_themes",
                has_context=bool(request.context)
            )
            
            # Generate cache key for this request
            cache_key = self._generate_request_cache_key(request)
            
            # Try to get from cache first
            cached_result = await cache_service.get(cache_key)
            if cached_result:
                self.log_debug("Returning cached prompt results")
                return PromptListResponse(**cached_result)
            
            # Generate query embedding
            query_text = self._build_query_text(request)
            query_embedding = await embedding_service.generate_query_embedding(query_text)
            
            # Search for similar prompts (get more results to filter and cache properly)
            max_results = request.max_results or self.top_k_results
            search_results = await vector_store_service.search_similar_prompts(
                query_embedding=query_embedding,
                theme=request.theme,
                top_k=max_results * 2
            )
            
            # Filter results by similarity threshold and exclude previous prompt
            filtered_results = [
                result for result in search_results 
                if result[1] >= self.similarity_threshold and result[0] != request.previous_prompt_id
            ]
            
            if not filtered_results:
                self.log_warning("No prompts found above similarity threshold", threshold=self.similarity_threshold)
                # Fallback to theme-based search (or all themes if no theme specified)
                fallback_results = await self._fallback_theme_search(request.theme, max_results)
                # Also filter out previous prompt from fallback results
                filtered_results = [
                    result for result in fallback_results 
                    if result[0] != request.previous_prompt_id
                ]
            
            # Convert to response format and limit to requested count
            prompts = []
            for prompt_id, similarity_score, metadata in filtered_results[:max_results]:
                # Get theme from metadata, with fallback
                theme_value = metadata.get("theme", "creativity")
                try:
                    theme = PromptTheme(theme_value)
                except ValueError:
                    # If theme is not in enum, default to creativity
                    theme = PromptTheme.CREATIVITY
                
                prompt_response = PromptResponse(
                    id=prompt_id,
                    text=metadata.get("text", ""),
                    theme=theme,
                    metadata=metadata,
                    similarity_score=similarity_score,
                    created_at=datetime.fromisoformat(metadata.get("created_at", datetime.utcnow().isoformat())),
                    updated_at=datetime.fromisoformat(metadata.get("updated_at", datetime.utcnow().isoformat()))
                )
                prompts.append(prompt_response)
            
            # Create response
            response = PromptListResponse(
                prompts=prompts,
                total_count=len(prompts),
                query_info={
                    "theme": request.theme.value if request.theme else "all_themes",
                    "similarity_threshold": self.similarity_threshold,
                    "search_method": "semantic_search",
                    "query_text": query_text,
                    "max_results": max_results
                }
            )
            
            # Cache the results
            await cache_service.set(cache_key, response.model_dump(), ttl=settings.cache_ttl)
            
            self.log_info("Successfully retrieved prompts", count=len(prompts))
            return response
            
        except Exception as e:
            self.log_error("Failed to get next prompt", error=str(e))
            raise RAGServiceException(
                "Failed to retrieve next prompt",
                error_code="PROMPT_RETRIEVAL_FAILED",
                details={"error": str(e), "request": request.model_dump()}
            )
    
    async def search_prompts(self, request: SearchRequest) -> PromptListResponse:
        """Search for prompts using semantic search."""
        try:
            self.log_info(
                "Searching prompts",
                query=request.query,
                theme=request.theme.value if request.theme else None
            )
            
            # Generate cache key
            cache_key = self._generate_search_cache_key(request)
            
            # Try cache first
            cached_result = await cache_service.get(cache_key)
            if cached_result:
                self.log_debug("Returning cached search results")
                return PromptListResponse(**cached_result)
            
            # Generate query embedding
            query_embedding = await embedding_service.generate_query_embedding(request.query)
            
            # Search vector store
            max_results = request.max_results or 10
            search_results = await vector_store_service.search_similar_prompts(
                query_embedding=query_embedding,
                theme=request.theme,
                top_k=max_results * 2
            )
            
            # Convert to response format and limit to requested count
            prompts = []
            for prompt_id, similarity_score, metadata in search_results[:max_results]:
                prompt_response = PromptResponse(
                    id=prompt_id,
                    text=metadata.get("text", ""),
                    theme=PromptTheme(metadata.get("theme", "general")),
                    metadata=metadata,
                    similarity_score=similarity_score,
                    created_at=datetime.fromisoformat(metadata.get("created_at", datetime.utcnow().isoformat())),
                    updated_at=datetime.fromisoformat(metadata.get("updated_at", datetime.utcnow().isoformat()))
                )
                prompts.append(prompt_response)
            
            # Create response
            response = PromptListResponse(
                prompts=prompts,
                total_count=len(prompts),
                query_info={
                    "query": request.query,
                    "theme": request.theme.value if request.theme else None,
                    "search_method": "semantic_search",
                    "similarity_threshold": self.similarity_threshold,
                    "max_results": max_results
                }
            )
            
            # Cache results
            await cache_service.set(cache_key, response.model_dump(), ttl=settings.cache_ttl)
            
            self.log_info("Search completed successfully", results_count=len(prompts))
            return response
            
        except Exception as e:
            self.log_error("Failed to search prompts", error=str(e))
            raise RAGServiceException(
                "Failed to search prompts",
                error_code="SEARCH_FAILED",
                details={"error": str(e), "request": request.model_dump()}
            )
    
    async def get_seed_prompts(self, theme: PromptTheme, count: int = 5) -> PromptListResponse:
        """Get initial seed prompts for a theme."""
        try:
            self.log_info("Getting seed prompts", theme=theme.value, count=count)
            
            # Generate cache key
            cache_key = f"seed_prompts:{theme.value}:{count}"
            
            # Try cache first
            cached_result = await cache_service.get(cache_key)
            if cached_result:
                self.log_debug("Returning cached seed prompts")
                return PromptListResponse(**cached_result)
            
            # Search by theme
            search_results = await vector_store_service.search_by_theme(theme, top_k=count)
            
            # Convert to response format
            prompts = []
            for prompt_id, similarity_score, metadata in search_results:
                prompt_response = PromptResponse(
                    id=prompt_id,
                    text=metadata.get("text", ""),
                    theme=theme,
                    metadata=metadata,
                    similarity_score=similarity_score,
                    created_at=datetime.fromisoformat(metadata.get("created_at", datetime.utcnow().isoformat())),
                    updated_at=datetime.fromisoformat(metadata.get("updated_at", datetime.utcnow().isoformat()))
                )
                prompts.append(prompt_response)
            
            # Create response
            response = PromptListResponse(
                prompts=prompts,
                total_count=len(prompts),
                query_info={
                    "theme": theme.value,
                    "search_method": "theme_based",
                    "purpose": "seed_prompts"
                }
            )
            
            # Cache results
            await cache_service.set(cache_key, response.model_dump(), ttl=settings.cache_ttl * 2)
            
            self.log_info("Seed prompts retrieved successfully", count=len(prompts))
            return response
            
        except Exception as e:
            self.log_error("Failed to get seed prompts", error=str(e))
            raise RAGServiceException(
                "Failed to retrieve seed prompts",
                error_code="SEED_PROMPTS_FAILED",
                details={"error": str(e), "theme": theme.value}
            )
    
    async def get_prompt_by_id(self, prompt_id: str) -> Optional[PromptResponse]:
        """Get a specific prompt by ID."""
        try:
            self.log_info("Getting prompt by ID", prompt_id=prompt_id)
            
            # Try to get from cache first
            cache_key = f"prompt:{prompt_id}"
            cached_result = await cache_service.get(cache_key)
            if cached_result:
                self.log_debug("Returning cached prompt")
                return PromptResponse(**cached_result)
            
            # Get from vector store
            vector_data = await vector_store_service.get_prompt_by_id(prompt_id)
            if not vector_data:
                raise PromptNotFoundError(
                    f"Prompt with ID {prompt_id} not found",
                    error_code="PROMPT_NOT_FOUND",
                    details={"prompt_id": prompt_id}
                )
            
            # Convert to response format
            metadata = vector_data["metadata"]
            prompt_response = PromptResponse(
                id=prompt_id,
                text=metadata.get("text", ""),
                theme=PromptTheme(metadata.get("theme", "general")),
                metadata=metadata,
                similarity_score=None,
                created_at=datetime.fromisoformat(metadata.get("created_at", datetime.utcnow().isoformat())),
                updated_at=datetime.fromisoformat(metadata.get("updated_at", datetime.utcnow().isoformat()))
            )
            
            # Cache the result
            await cache_service.set(cache_key, prompt_response.model_dump(), ttl=settings.cache_ttl)
            
            self.log_info("Prompt retrieved successfully", prompt_id=prompt_id)
            return prompt_response
            
        except PromptNotFoundError:
            raise
        except Exception as e:
            self.log_error("Failed to get prompt by ID", prompt_id=prompt_id, error=str(e))
            raise RAGServiceException(
                "Failed to retrieve prompt by ID",
                error_code="PROMPT_BY_ID_FAILED",
                details={"error": str(e), "prompt_id": prompt_id}
            )
    
    def _build_query_text(self, request: PromptRequest) -> str:
        """Build query text for semantic search."""
        query_parts = []
        
        # Include theme if provided, otherwise search all themes
        if request.theme:
            query_parts.append(f"theme: {request.theme.value}")
        else:
            query_parts.append("reflection prompt")
        
        # Only include context if provided
        if request.context:
            query_parts.append(f"context: {request.context}")
        
        # Add follow-up indicator if previous prompt is provided
        if request.previous_prompt_id:
            query_parts.append("follow-up prompt")
        
        return " ".join(query_parts)
    
    def _generate_request_cache_key(self, request: PromptRequest) -> str:
        """Generate cache key for a prompt request."""
        key_parts = [
            "next_prompt",
            request.theme.value if request.theme else "all_themes",
            hash(request.context) if request.context else "no_context",
            hash(request.previous_prompt_id) if request.previous_prompt_id else "no_previous",
            str(request.max_results or self.top_k_results)
        ]
        return ":".join(map(str, key_parts))
    
    def _generate_search_cache_key(self, request: SearchRequest) -> str:
        """Generate cache key for a search request."""
        key_parts = [
            "search",
            hash(request.query),
            request.theme.value if request.theme else "all",
            str(request.max_results or 10)
        ]
        return ":".join(map(str, key_parts))
    
    async def _fallback_theme_search(
        self, 
        theme: Optional[PromptTheme], 
        max_results: Optional[int]
    ) -> List[Tuple[str, float, Dict[str, Any]]]:
        """Fallback to theme-based search when semantic search fails."""
        if theme:
            self.log_info("Using fallback theme search", theme=theme.value)
            results = await vector_store_service.search_by_theme(
                theme, 
                top_k=max_results or self.top_k_results
            )
        else:
            self.log_info("Using fallback search across all themes")
            # For all themes, we'll use a generic embedding
            # Generate a simple embedding for "reflection prompt"
            try:
                generic_embedding = await embedding_service.generate_embedding("reflection prompt")
                results = await vector_store_service.search_similar_prompts(
                    query_embedding=generic_embedding,
                    theme=None,
                    top_k=max_results or self.top_k_results
                )
            except Exception as e:
                self.log_error("Failed to generate generic embedding for fallback", error=str(e))
                # Return empty results if embedding generation fails
                results = []
        
        return results
    
    async def clear_cache_pattern(self, pattern: str) -> bool:
        """Clear cache entries matching a pattern."""
        try:
            self.log_info("Clearing cache pattern", pattern=pattern)
            result = await cache_service.clear_pattern(pattern)
            self.log_info("Cache pattern cleared successfully", pattern=pattern)
            return result
        except Exception as e:
            self.log_error("Failed to clear cache pattern", pattern=pattern, error=str(e))
            return False
    
    async def get_service_stats(self) -> Dict[str, Any]:
        """Get statistics about the RAG service."""
        try:
            # Get stats from all services
            embedding_info = await embedding_service.get_embedding_info()
            vector_stats = await vector_store_service.get_index_stats()
            cache_stats = await cache_service.get_cache_stats()
            
            return {
                "rag_service": {
                    "similarity_threshold": self.similarity_threshold,
                    "top_k_results": self.top_k_results
                },
                "embedding_service": embedding_info,
                "vector_store": vector_stats,
                "cache": cache_stats,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            self.log_error("Failed to get service stats", error=str(e))
            return {"error": str(e)}


# Global RAG service instance
rag_service = RAGService()
