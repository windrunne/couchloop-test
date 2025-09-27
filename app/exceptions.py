from typing import Optional, Dict, Any


class RAGServiceException(Exception):
    """Base exception for RAG service errors."""
    
    def __init__(
        self, 
        message: str, 
        error_code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)


class EmbeddingServiceError(RAGServiceException):
    """Exception raised when embedding service fails."""
    pass


class VectorStoreError(RAGServiceException):
    """Exception raised when vector store operations fail."""
    pass


class CacheError(RAGServiceException):
    """Exception raised when cache operations fail."""
    pass


class PromptNotFoundError(RAGServiceException):
    """Exception raised when a prompt is not found."""
    pass