import asyncio
import json
import uuid
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.logging_config import LoggingMixin
from app.exceptions import RAGServiceException
from app.models import PromptMetadata, PromptTheme
from app.services.embedding_service import embedding_service
from app.services.vector_store_service import vector_store_service
from app.services.cache_service import cache_service


class ETLService(LoggingMixin):
    """Service for Extract, Transform, Load operations on prompts."""
    
    def __init__(self):
        """Initialize the ETL service."""
        self.batch_size = 25  # Process prompts in batches (optimized for OpenAI batch API)
        self.embedding_batch_size = 25  # Batch size for embedding generation
        self.log_info("ETL service initialized")
    
    async def extract_prompts_from_file(self, file_path: str) -> List[Dict[str, Any]]:
        """Extract prompts from a JSON file."""
        try:
            file_path = Path(file_path)
            if not file_path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")
            
            self.log_info("Extracting prompts from file", file_path=str(file_path))
            
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if not isinstance(data, list):
                raise ValueError("File must contain a list of prompts")
            
            self.log_info("Successfully extracted prompts", count=len(data))
            return data
            
        except Exception as e:
            self.log_error("Failed to extract prompts from file", file_path=file_path, error=str(e))
            raise RAGServiceException(
                "Failed to extract prompts from file",
                error_code="EXTRACTION_FAILED",
                details={"error": str(e), "file_path": file_path}
            )
    
    async def extract_prompts_from_dict(self, prompts_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Extract prompts from a dictionary/list."""
        try:
            self.log_info("Extracting prompts from dictionary", count=len(prompts_data))
            
            if not isinstance(prompts_data, list):
                raise ValueError("Data must be a list of prompts")
            
            return prompts_data
            
        except Exception as e:
            self.log_error("Failed to extract prompts from dictionary", error=str(e))
            raise RAGServiceException(
                "Failed to extract prompts from dictionary",
                error_code="EXTRACTION_FAILED",
                details={"error": str(e)}
            )
    
    async def transform_prompts(
        self, 
        raw_prompts: List[Dict[str, Any]]
    ) -> List[PromptMetadata]:
        """Transform raw prompt data into PromptMetadata objects."""
        try:
            self.log_info("Transforming prompts", count=len(raw_prompts))
            
            transformed_prompts = []
            
            for i, prompt_data in enumerate(raw_prompts):
                try:
                    # Validate required fields
                    if "text" not in prompt_data:
                        self.log_warning("Skipping prompt without text", index=i)
                        continue
                    
                    if "theme" not in prompt_data:
                        self.log_warning("Skipping prompt without theme", index=i)
                        continue
                    
                    # Parse timestamps, handling 'Z' suffix
                    created_at_str = prompt_data.get("created_at", datetime.utcnow().isoformat())
                    updated_at_str = prompt_data.get("updated_at", datetime.utcnow().isoformat())
                    
                    # Remove 'Z' suffix if present and parse
                    if created_at_str.endswith('Z'):
                        created_at_str = created_at_str[:-1]
                    if updated_at_str.endswith('Z'):
                        updated_at_str = updated_at_str[:-1]
                    
                    # Create PromptMetadata object
                    prompt_metadata = PromptMetadata(
                        prompt_id=prompt_data.get("id", str(uuid.uuid4())),
                        theme=PromptTheme(prompt_data["theme"]),
                        text=prompt_data["text"],
                        tags=prompt_data.get("tags", []),
                        difficulty_level=prompt_data.get("difficulty_level"),
                        estimated_duration=prompt_data.get("estimated_duration"),
                        created_at=datetime.fromisoformat(created_at_str),
                        updated_at=datetime.fromisoformat(updated_at_str)
                    )
                    
                    transformed_prompts.append(prompt_metadata)
                    
                except Exception as e:
                    self.log_error("Failed to transform prompt", index=i, error=str(e))
                    continue
            
            self.log_info("Successfully transformed prompts", 
                         original_count=len(raw_prompts),
                         transformed_count=len(transformed_prompts))
            
            return transformed_prompts
            
        except Exception as e:
            self.log_error("Failed to transform prompts", error=str(e))
            raise RAGServiceException(
                "Failed to transform prompts",
                error_code="TRANSFORMATION_FAILED",
                details={"error": str(e)}
            )
    
    async def load_prompts_to_vector_store(
        self, 
        prompts: List[PromptMetadata]
    ) -> Dict[str, Any]:
        """Load prompts with embeddings to the vector store."""
        try:
            self.log_info("Loading prompts to vector store", count=len(prompts))
            
            # Initialize vector store
            await vector_store_service.initialize_index()
            
            # Process in batches
            total_processed = 0
            total_failed = 0
            
            for i in range(0, len(prompts), self.batch_size):
                batch = prompts[i:i + self.batch_size]
                self.log_info("Processing batch", batch_start=i, batch_size=len(batch))
                
                try:
                    # Generate embeddings for the batch using optimized batch size
                    batch_texts = [prompt.text for prompt in batch]
                    embeddings = await embedding_service.generate_embeddings_batch(
                        batch_texts, 
                        batch_size=self.embedding_batch_size
                    )
                    
                    # Upsert to vector store
                    await vector_store_service.upsert_prompts(batch, embeddings)
                    
                    total_processed += len(batch)
                    self.log_info("Batch processed successfully", 
                                 batch_start=i, 
                                 batch_size=len(batch))
                    
                except Exception as e:
                    self.log_error("Failed to process batch", 
                                  batch_start=i, 
                                  batch_size=len(batch), 
                                  error=str(e))
                    total_failed += len(batch)
                    continue
            
            # Invalidate relevant caches
            await self._invalidate_caches(prompts)
            
            result = {
                "total_prompts": len(prompts),
                "processed": total_processed,
                "failed": total_failed,
                "success_rate": total_processed / len(prompts) if prompts else 0
            }
            
            self.log_info("Loading completed", **result)
            return result
            
        except Exception as e:
            self.log_error("Failed to load prompts to vector store", error=str(e))
            raise RAGServiceException(
                "Failed to load prompts to vector store",
                error_code="LOADING_FAILED",
                details={"error": str(e)}
            )
    
    async def process_prompts_from_file(self, file_path: str) -> Dict[str, Any]:
        """Complete ETL process from file."""
        try:
            self.log_info("Starting ETL process from file", file_path=file_path)
            
            # Extract
            raw_prompts = await self.extract_prompts_from_file(file_path)
            
            # Transform
            transformed_prompts = await self.transform_prompts(raw_prompts)
            
            # Load
            load_result = await self.load_prompts_to_vector_store(transformed_prompts)
            
            result = {
                "file_path": file_path,
                "extracted_count": len(raw_prompts),
                "transformed_count": len(transformed_prompts),
                "load_result": load_result,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            self.log_info("ETL process completed", **result)
            return result
            
        except Exception as e:
            self.log_error("ETL process failed", file_path=file_path, error=str(e))
            raise RAGServiceException(
                "ETL process failed",
                error_code="ETL_FAILED",
                details={"error": str(e), "file_path": file_path}
            )
        finally:
            try:
                await asyncio.sleep(0.1)
            except Exception:
                pass
    
    async def process_prompts_from_data(self, prompts_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Complete ETL process from data."""
        try:
            self.log_info("Starting ETL process from data", count=len(prompts_data))
            
            raw_prompts = await self.extract_prompts_from_dict(prompts_data)
            
            transformed_prompts = await self.transform_prompts(raw_prompts)
            
            load_result = await self.load_prompts_to_vector_store(transformed_prompts)
            
            result = {
                "extracted_count": len(raw_prompts),
                "transformed_count": len(transformed_prompts),
                "load_result": load_result,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            self.log_info("ETL process completed", **result)
            return result
            
        except Exception as e:
            self.log_error("ETL process failed", error=str(e))
            raise RAGServiceException(
                "ETL process failed",
                error_code="ETL_FAILED",
                details={"error": str(e)}
            )
    
    async def add_single_prompt(self, prompt_data: Dict[str, Any]) -> Dict[str, Any]:
        """Add a single prompt to the vector store."""
        try:
            self.log_info("Adding single prompt")
            
            transformed_prompts = await self.transform_prompts([prompt_data])
            
            if not transformed_prompts:
                raise ValueError("Failed to transform prompt")
            
            load_result = await self.load_prompts_to_vector_store(transformed_prompts)
            
            result = {
                "prompt_id": transformed_prompts[0].prompt_id,
                "load_result": load_result,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            self.log_info("Single prompt added successfully", **result)
            return result
            
        except Exception as e:
            self.log_error("Failed to add single prompt", error=str(e))
            raise RAGServiceException(
                "Failed to add single prompt",
                error_code="ADD_PROMPT_FAILED",
                details={"error": str(e)}
            )
    
    async def update_prompt(self, prompt_id: str, prompt_data: Dict[str, Any]) -> Dict[str, Any]:
        """Update an existing prompt."""
        try:
            self.log_info("Updating prompt", prompt_id=prompt_id)
            
            prompt_data["id"] = prompt_id
            prompt_data["updated_at"] = datetime.utcnow().isoformat()
            
            result = await self.add_single_prompt(prompt_data)
            
            await cache_service.delete(f"prompt:{prompt_id}")
            
            self.log_info("Prompt updated successfully", prompt_id=prompt_id)
            return result
            
        except Exception as e:
            self.log_error("Failed to update prompt", prompt_id=prompt_id, error=str(e))
            raise RAGServiceException(
                "Failed to update prompt",
                error_code="UPDATE_PROMPT_FAILED",
                details={"error": str(e), "prompt_id": prompt_id}
            )
    
    async def delete_prompt(self, prompt_id: str) -> Dict[str, Any]:
        """Delete a prompt from the vector store."""
        try:
            self.log_info("Deleting prompt", prompt_id=prompt_id)
            
            success = await vector_store_service.delete_prompt(prompt_id)
            
            if not success:
                raise ValueError("Failed to delete prompt from vector store")
            
            await cache_service.delete(f"prompt:{prompt_id}")
            
            result = {
                "prompt_id": prompt_id,
                "deleted": success,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            self.log_info("Prompt deleted successfully", **result)
            return result
            
        except Exception as e:
            self.log_error("Failed to delete prompt", prompt_id=prompt_id, error=str(e))
            raise RAGServiceException(
                "Failed to delete prompt",
                error_code="DELETE_PROMPT_FAILED",
                details={"error": str(e), "prompt_id": prompt_id}
            )
    
    async def _invalidate_caches(self, prompts: List[PromptMetadata]) -> None:
        """Invalidate relevant caches after loading prompts."""
        try:
            themes = set(prompt.theme for prompt in prompts)
            
            for theme in themes:
                await cache_service.invalidate_theme_cache(theme.value)
            
            self.log_info("Caches invalidated", themes=[theme.value for theme in themes])
            
        except Exception as e:
            self.log_error("Failed to invalidate caches", error=str(e))
    
    async def get_etl_stats(self) -> Dict[str, Any]:
        """Get ETL service statistics."""
        try:
            vector_stats = await vector_store_service.get_index_stats()
            
            return {
                "etl_service": {
                    "batch_size": self.batch_size
                },
                "vector_store": vector_stats,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            self.log_error("Failed to get ETL stats", error=str(e))
            return {"error": str(e)}


# Global ETL service instance
etl_service = ETLService()
