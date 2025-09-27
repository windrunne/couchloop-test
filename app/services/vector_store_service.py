from typing import List, Dict, Any, Optional, Tuple
from pinecone import Pinecone, ServerlessSpec
import asyncio
from datetime import datetime

from app.config import settings
from app.logging_config import LoggingMixin
from app.exceptions import VectorStoreError
from app.models import PromptMetadata, PromptTheme


class VectorStoreService(LoggingMixin):
    """Service for managing vector operations with Pinecone."""
    
    def __init__(self):
        """Initialize the vector store service."""
        self.pc = Pinecone(api_key=settings.pinecone_api_key)
        self.index_name = settings.pinecone_index_name
        self.dimension = settings.embedding_dimension
        self.index = None
        self.log_info("Vector store service initialized", index_name=self.index_name)
    
    async def initialize_index(self) -> None:
        """Initialize or connect to the Pinecone index."""
        try:
            existing_indexes = [idx.name for idx in self.pc.list_indexes()]
            if self.index_name not in existing_indexes:
                self.log_info("Creating new Pinecone index", index_name=self.index_name)
                
                self.pc.create_index(
                    name=self.index_name,
                    dimension=self.dimension,
                    metric="cosine",
                    spec=ServerlessSpec(
                        cloud="aws",
                        region="us-east-1"
                    )
                )
                
                while not self.pc.describe_index(self.index_name).status['ready']:
                    await asyncio.sleep(1)
                
                self.log_info("Pinecone index created successfully")
            else:
                self.log_info("Connecting to existing Pinecone index")
            
            self.index = self.pc.Index(self.index_name)
            
            stats = self.index.describe_index_stats()
            self.log_info("Connected to Pinecone index", 
                         total_vectors=stats.total_vector_count,
                         dimension=stats.dimension)
            
        except Exception as e:
            self.log_error("Failed to initialize Pinecone index", error=str(e))
            raise VectorStoreError(
                "Failed to initialize vector store",
                error_code="INITIALIZATION_FAILED",
                details={"error": str(e)}
            )
    
    async def upsert_prompts(
        self, 
        prompts: List[PromptMetadata], 
        embeddings: List[List[float]]
    ) -> None:
        """Upsert prompts with their embeddings to the vector store."""
        if not self.index:
            await self.initialize_index()
        
        if len(prompts) != len(embeddings):
            raise VectorStoreError(
                "Mismatch between prompts and embeddings count",
                error_code="COUNT_MISMATCH"
            )
        
        try:
            vectors = []
            for prompt, embedding in zip(prompts, embeddings):
                vector_data = {
                    "id": prompt.prompt_id,
                    "values": embedding,
                    "metadata": {
                        "theme": prompt.theme.value,
                        "text": prompt.text,
                        "tags": prompt.tags,
                        "difficulty_level": prompt.difficulty_level,
                        "estimated_duration": prompt.estimated_duration,
                        "created_at": prompt.created_at.isoformat(),
                        "updated_at": prompt.updated_at.isoformat()
                    }
                }
                vectors.append(vector_data)
            
            self.log_info("Upserting vectors to Pinecone", vector_count=len(vectors))
            
            batch_size = 100
            for i in range(0, len(vectors), batch_size):
                batch = vectors[i:i + batch_size]
                self.index.upsert(vectors=batch)
                self.log_debug("Upserted batch", batch_start=i, batch_size=len(batch))
            
            self.log_info("Successfully upserted all vectors")
            
        except Exception as e:
            self.log_error("Failed to upsert vectors", error=str(e))
            raise VectorStoreError(
                "Failed to upsert vectors to vector store",
                error_code="UPSERT_FAILED",
                details={"error": str(e)}
            )
    
    async def search_similar_prompts(
        self,
        query_embedding: List[float],
        theme: Optional[PromptTheme] = None,
        top_k: int = 5,
        filter_dict: Optional[Dict[str, Any]] = None
    ) -> List[Tuple[str, float, Dict[str, Any]]]:
        """Search for similar prompts using vector similarity."""
        if not self.index:
            await self.initialize_index()
        
        try:
            search_filter = filter_dict or {}
            if theme:
                search_filter["theme"] = {"$eq": theme.value}
            
            self.log_debug(
                "Searching similar prompts",
                query_dimension=len(query_embedding),
                theme=theme.value if theme else None,
                top_k=top_k,
                filter=search_filter
            )
            
            search_response = self.index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter=search_filter if search_filter else None
            )
            
            results = []
            for match in search_response.matches:
                prompt_id = match.id
                similarity_score = match.score
                metadata = match.metadata
                
                results.append((prompt_id, similarity_score, metadata))
            
            self.log_info(
                "Vector search completed",
                results_count=len(results),
                top_score=results[0][1] if results else 0
            )
            
            return results
            
        except Exception as e:
            self.log_error("Failed to search similar prompts", error=str(e))
            raise VectorStoreError(
                "Failed to search similar prompts",
                error_code="SEARCH_FAILED",
                details={"error": str(e)}
            )
    
    async def get_prompt_by_id(self, prompt_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific prompt by ID."""
        if not self.index:
            await self.initialize_index()
        
        try:
            response = self.index.fetch(ids=[prompt_id])
            
            if prompt_id in response.vectors:
                vector_data = response.vectors[prompt_id]
                return {
                    "id": prompt_id,
                    "values": vector_data.values,
                    "metadata": vector_data.metadata
                }
            
            return None
            
        except Exception as e:
            self.log_error("Failed to fetch prompt by ID", prompt_id=prompt_id, error=str(e))
            raise VectorStoreError(
                "Failed to fetch prompt by ID",
                error_code="FETCH_FAILED",
                details={"error": str(e), "prompt_id": prompt_id}
            )
    
    async def delete_prompt(self, prompt_id: str) -> bool:
        """Delete a prompt from the vector store."""
        if not self.index:
            await self.initialize_index()
        
        try:
            self.index.delete(ids=[prompt_id])
            self.log_info("Deleted prompt from vector store", prompt_id=prompt_id)
            return True
            
        except Exception as e:
            self.log_error("Failed to delete prompt", prompt_id=prompt_id, error=str(e))
            raise VectorStoreError(
                "Failed to delete prompt",
                error_code="DELETE_FAILED",
                details={"error": str(e), "prompt_id": prompt_id}
            )
    
    async def get_index_stats(self) -> Dict[str, Any]:
        """Get statistics about the vector store index."""
        if not self.index:
            await self.initialize_index()
        
        try:
            stats = self.index.describe_index_stats()
            return {
                "total_vector_count": stats.total_vector_count,
                "dimension": stats.dimension,
                "index_fullness": stats.index_fullness,
                "namespaces": stats.namespaces
            }
            
        except Exception as e:
            self.log_error("Failed to get index stats", error=str(e))
            raise VectorStoreError(
                "Failed to get index statistics",
                error_code="STATS_FAILED",
                details={"error": str(e)}
            )
    
    async def search_by_theme(
        self,
        theme: PromptTheme,
        top_k: int = 10
    ) -> List[Tuple[str, float, Dict[str, Any]]]:
        """Search for prompts by theme using metadata filtering."""
        if not self.index:
            await self.initialize_index()
        
        try:
            dummy_vector = [0.0] * self.dimension
            
            search_response = self.index.query(
                vector=dummy_vector,
                top_k=top_k,
                include_metadata=True,
                filter={"theme": {"$eq": theme.value}}
            )
            
            results = []
            for match in search_response.matches:
                results.append((match.id, match.score, match.metadata))
            
            self.log_info("Theme search completed", theme=theme.value, results_count=len(results))
            return results
            
        except Exception as e:
            self.log_error("Failed to search by theme", theme=theme.value, error=str(e))
            raise VectorStoreError(
                "Failed to search prompts by theme",
                error_code="THEME_SEARCH_FAILED",
                details={"error": str(e), "theme": theme.value}
            )
    
    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on the vector store."""
        try:
            if not self.index:
                await self.initialize_index()
            
            stats = await self.get_index_stats()
            
            return {
                "status": "healthy",
                "index_name": self.index_name,
                "stats": stats,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            self.log_error("Vector store health check failed", error=str(e))
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            }
    
    async def close(self) -> None:
        """Close vector store connections."""
        try:
            self.index = None
            self.log_info("Vector store service closed")
        except Exception as e:
            self.log_error("Error closing vector store service", error=str(e))


# Global vector store service instance
vector_store_service = VectorStoreService()
