import asyncio
from typing import List, Dict, Any, Optional
import openai
from openai import AsyncOpenAI
import tiktoken
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential
import numpy as np

from app.config import settings
from app.logging_config import LoggingMixin
from app.exceptions import EmbeddingServiceError


class EmbeddingService(LoggingMixin):
    """Service for generating text embeddings using OpenAI."""
    
    def __init__(self):
        """Initialize the embedding service."""
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            http_client=httpx.AsyncClient(
                timeout=httpx.Timeout(30.0),
                limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
            )
        )
        self.model = settings.embedding_model
        self.dimension = settings.embedding_dimension
        self.encoding = tiktoken.encoding_for_model("text-embedding-ada-002")
        self.log_info("Embedding service initialized", model=self.model)
    
    def _count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        return len(self.encoding.encode(text))
    
    def _validate_text_length(self, text: str) -> None:
        """Validate text length for embedding model."""
        token_count = self._count_tokens(text)
        max_tokens = 8191
        
        if token_count > max_tokens:
            raise EmbeddingServiceError(
                f"Text too long: {token_count} tokens (max: {max_tokens})",
                error_code="TEXT_TOO_LONG",
                details={"token_count": token_count, "max_tokens": max_tokens}
            )
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for a single text."""
        try:
            self._validate_text_length(text)
            
            self.log_debug("Generating embedding", text_length=len(text))
            
            response = await self.client.embeddings.create(
                model=self.model,
                input=text,
                encoding_format="float"
            )
            
            embedding = response.data[0].embedding
            
            self.log_debug(
                "Embedding generated successfully",
                embedding_dimension=len(embedding),
                usage=response.usage.model_dump()
            )
            
            return embedding
            
        except openai.RateLimitError as e:
            self.log_error("OpenAI rate limit exceeded", error=str(e))
            raise EmbeddingServiceError(
                "Rate limit exceeded for embedding generation",
                error_code="RATE_LIMIT_EXCEEDED",
                details={"error": str(e)}
            )
        except openai.APIError as e:
            self.log_error("OpenAI API error", error=str(e))
            raise EmbeddingServiceError(
                "OpenAI API error during embedding generation",
                error_code="API_ERROR",
                details={"error": str(e)}
            )
        except Exception as e:
            self.log_error("Unexpected error in embedding generation", error=str(e))
            raise EmbeddingServiceError(
                "Unexpected error during embedding generation",
                error_code="UNEXPECTED_ERROR",
                details={"error": str(e)}
            )
    
    async def generate_embeddings_batch(
        self, 
        texts: List[str], 
        batch_size: int = 100
    ) -> List[List[float]]:
        """Generate embeddings for multiple texts in batches using parallel processing."""
        if not texts:
            return []
        
        self.log_info("Generating batch embeddings", total_texts=len(texts), batch_size=batch_size)
        
        embeddings = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            self.log_debug("Processing batch", batch_start=i, batch_size=len(batch))
            
            try:
                batch_embeddings = await self._generate_batch_embeddings_openai(batch)
                embeddings.extend(batch_embeddings)
                self.log_debug("Batch processed successfully", batch_start=i, batch_size=len(batch))
                
            except Exception as e:
                self.log_error("Failed to process batch with OpenAI batch API, falling back to individual requests", 
                              batch_start=i, batch_size=len(batch), error=str(e))
                
                batch_embeddings = await asyncio.gather(
                    *[self.generate_embedding(text) for text in batch],
                    return_exceptions=True
                )
                
                for j, result in enumerate(batch_embeddings):
                    if isinstance(result, Exception):
                        self.log_error(
                            "Failed to generate embedding for text in batch",
                            batch_index=i + j,
                            error=str(result)
                        )
                        raise result
                    embeddings.append(result)
        
        self.log_info("Batch embeddings generated successfully", total_embeddings=len(embeddings))
        return embeddings
    
    async def _generate_batch_embeddings_openai(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenAI's batch API for better performance."""
        try:
            self.log_debug("Using OpenAI batch API", text_count=len(texts))
            
            response = await self.client.embeddings.create(
                model=self.model,
                input=texts,
                encoding_format="float"
            )
            
            embeddings = [item.embedding for item in response.data]
            
            self.log_debug(
                "OpenAI batch API completed",
                embeddings_count=len(embeddings),
                usage=response.usage.model_dump()
            )
            
            return embeddings
            
        except openai.RateLimitError as e:
            self.log_error("OpenAI rate limit exceeded in batch API", error=str(e))
            raise EmbeddingServiceError(
                "Rate limit exceeded for batch embedding generation",
                error_code="RATE_LIMIT_EXCEEDED",
                details={"error": str(e)}
            )
        except openai.APIError as e:
            self.log_error("OpenAI API error in batch API", error=str(e))
            raise EmbeddingServiceError(
                "OpenAI API error during batch embedding generation",
                error_code="API_ERROR",
                details={"error": str(e)}
            )
        except Exception as e:
            self.log_error("Unexpected error in batch API", error=str(e))
            raise EmbeddingServiceError(
                "Unexpected error during batch embedding generation",
                error_code="UNEXPECTED_ERROR",
                details={"error": str(e)}
            )
    
    async def generate_query_embedding(self, query: str) -> List[float]:
        """Generate embedding for search query with optimization."""
        processed_query = self._preprocess_query(query)
        return await self.generate_embedding(processed_query)
    
    def _preprocess_query(self, query: str) -> str:
        """Preprocess query for better embedding results."""
        query = query.strip().lower()
        
        context_keywords = [
            "reflection prompt", "self-reflection", "personal growth",
            "mindfulness", "motivation", "creativity"
        ]
        
        has_context = any(keyword in query for keyword in context_keywords)
        
        if not has_context:
            query = f"reflection prompt: {query}"
        
        return query
    
    def calculate_similarity(self, embedding1: List[float], embedding2: List[float]) -> float:
        """Calculate cosine similarity between two embeddings."""
        try:
            vec1 = np.array(embedding1)
            vec2 = np.array(embedding2)
            
            dot_product = np.dot(vec1, vec2)
            norm1 = np.linalg.norm(vec1)
            norm2 = np.linalg.norm(vec2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
            
            similarity = dot_product / (norm1 * norm2)
            return float(similarity)
            
        except Exception as e:
            self.log_error("Error calculating similarity", error=str(e))
            return 0.0
    
    async def get_embedding_info(self) -> Dict[str, Any]:
        """Get information about the embedding service."""
        return {
            "model": self.model,
            "dimension": self.dimension,
            "max_tokens": 8191,
            "encoding": "tiktoken"
        }
    
    async def close(self) -> None:
        """Close the OpenAI client and HTTP connections."""
        try:
            if hasattr(self.client, '_client') and self.client._client:
                await self.client._client.aclose()
            self.log_info("Embedding service connections closed")
        except Exception as e:
            self.log_error("Error closing embedding service connections", error=str(e))


embedding_service = EmbeddingService()
