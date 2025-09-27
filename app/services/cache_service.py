import json
import pickle
from typing import Any, Optional, Dict, List
import redis.asyncio as redis
from datetime import datetime, timedelta

from app.config import settings
from app.logging_config import LoggingMixin
from app.exceptions import CacheError


class CacheService(LoggingMixin):
    """Service for managing Redis-based caching operations."""
    
    def __init__(self):
        """Initialize the cache service."""
        self.redis_url = settings.redis_url
        self.redis_password = settings.redis_password
        self.default_ttl = settings.cache_ttl
        self.max_cache_size = settings.max_cache_size
        self.redis_client = None
        self.log_info("Cache service initialized", redis_url=self.redis_url)
    
    async def initialize(self) -> None:
        """Initialize Redis connection."""
        try:
            self.redis_client = redis.from_url(
                self.redis_url,
                password=self.redis_password,
                decode_responses=False,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
                health_check_interval=30
            )
            
            await self.redis_client.ping()
            self.log_info("Redis connection established successfully")
            
        except Exception as e:
            self.log_error("Failed to initialize Redis connection", error=str(e))
            raise CacheError(
                "Failed to initialize cache service",
                error_code="INITIALIZATION_FAILED",
                details={"error": str(e)}
            )
    
    async def _ensure_connection(self) -> None:
        """Ensure Redis connection is available."""
        if not self.redis_client:
            await self.initialize()
    
    def _serialize_value(self, value: Any) -> bytes:
        """Serialize value for storage in Redis."""
        try:
            return json.dumps(value, default=self._json_serializer).encode('utf-8')
        except Exception as e:
            self.log_error("Failed to serialize value", error=str(e))
            raise CacheError(
                "Failed to serialize cache value",
                error_code="SERIALIZATION_FAILED",
                details={"error": str(e)}
            )
    
    def _json_serializer(self, obj):
        """Custom JSON serializer for datetime and other objects."""
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif hasattr(obj, 'model_dump'):
            return obj.model_dump()
        elif hasattr(obj, '__dict__'):
            return obj.__dict__
        else:
            return str(obj)
    
    def _deserialize_value(self, value: bytes) -> Any:
        """Deserialize value from Redis storage."""
        try:
            try:
                return json.loads(value.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError):
                return pickle.loads(value)
        except Exception as e:
            self.log_error("Failed to deserialize value", error=str(e))
            raise CacheError(
                "Failed to deserialize cache value",
                error_code="DESERIALIZATION_FAILED",
                details={"error": str(e)}
            )
    
    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        try:
            await self._ensure_connection()
            
            value = await self.redis_client.get(key)
            if value is None:
                return None
            
            return self._deserialize_value(value)
            
        except Exception as e:
            self.log_error("Failed to get value from cache", key=key, error=str(e))
            return None
    
    async def set(
        self, 
        key: str, 
        value: Any, 
        ttl: Optional[int] = None
    ) -> bool:
        """Set value in cache with optional TTL."""
        try:
            await self._ensure_connection()
            
            serialized_value = self._serialize_value(value)
            ttl = ttl or self.default_ttl
            
            await self.redis_client.setex(key, ttl, serialized_value)
            
            self.log_debug("Value cached successfully", key=key, ttl=ttl)
            return True
            
        except Exception as e:
            self.log_error("Failed to set value in cache", key=key, error=str(e))
            raise CacheError(
                "Failed to set cache value",
                error_code="SET_FAILED",
                details={"error": str(e), "key": key}
            )
    
    async def delete(self, key: str) -> bool:
        """Delete value from cache."""
        try:
            await self._ensure_connection()
            
            result = await self.redis_client.delete(key)
            self.log_debug("Value deleted from cache", key=key, deleted=bool(result))
            return bool(result)
            
        except Exception as e:
            self.log_error("Failed to delete value from cache", key=key, error=str(e))
            raise CacheError(
                "Failed to delete cache value",
                error_code="DELETE_FAILED",
                details={"error": str(e), "key": key}
            )
    
    async def exists(self, key: str) -> bool:
        """Check if key exists in cache."""
        try:
            await self._ensure_connection()
            
            result = await self.redis_client.exists(key)
            return bool(result)
            
        except Exception as e:
            self.log_error("Failed to check key existence", key=key, error=str(e))
            return False
    
    async def get_or_set(
        self, 
        key: str, 
        factory_func, 
        ttl: Optional[int] = None,
        *args, 
        **kwargs
    ) -> Any:
        """Get value from cache or set it using factory function."""
        try:
            cached_value = await self.get(key)
            if cached_value is not None:
                self.log_debug("Cache hit", key=key)
                return cached_value
            
            self.log_debug("Cache miss, generating value", key=key)
            
            if asyncio.iscoroutinefunction(factory_func):
                value = await factory_func(*args, **kwargs)
            else:
                value = factory_func(*args, **kwargs)
            
            await self.set(key, value, ttl)
            
            return value
            
        except Exception as e:
            self.log_error("Failed in get_or_set", key=key, error=str(e))
            raise CacheError(
                "Failed in get_or_set operation",
                error_code="GET_OR_SET_FAILED",
                details={"error": str(e), "key": key}
            )
    
    async def cache_prompt_results(
        self, 
        query: str, 
        theme: Optional[str], 
        results: List[Dict[str, Any]],
        ttl: Optional[int] = None
    ) -> None:
        """Cache prompt search results."""
        cache_key = self._generate_prompt_cache_key(query, theme)
        await self.set(cache_key, results, ttl)
    
    async def get_cached_prompt_results(
        self, 
        query: str, 
        theme: Optional[str]
    ) -> Optional[List[Dict[str, Any]]]:
        """Get cached prompt search results."""
        cache_key = self._generate_prompt_cache_key(query, theme)
        return await self.get(cache_key)
    
    def _generate_prompt_cache_key(self, query: str, theme: Optional[str]) -> str:
        """Generate cache key for prompt search results."""
        theme_part = f":{theme}" if theme else ""
        return f"prompt_search:{hash(query)}{theme_part}"
    
    async def cache_embedding(
        self, 
        text: str, 
        embedding: List[float], 
        ttl: Optional[int] = None
    ) -> None:
        """Cache text embedding."""
        cache_key = f"embedding:{hash(text)}"
        await self.set(cache_key, embedding, ttl)
    
    async def get_cached_embedding(self, text: str) -> Optional[List[float]]:
        """Get cached text embedding."""
        cache_key = f"embedding:{hash(text)}"
        return await self.get(cache_key)
    
    async def clear_pattern(self, pattern: str) -> bool:
        """Clear all cache entries matching a pattern."""
        try:
            await self._ensure_connection()
            
            keys = await self.redis_client.keys(pattern)
            
            if keys:
                await self.redis_client.delete(*keys)
                self.log_info("Cleared cache pattern", pattern=pattern, keys_count=len(keys))
                return True
            else:
                self.log_info("No keys found for pattern", pattern=pattern)
                return False
            
        except Exception as e:
            self.log_error("Failed to clear cache pattern", pattern=pattern, error=str(e))
            return False
    
    async def invalidate_theme_cache(self, theme: str) -> None:
        """Invalidate all cache entries for a specific theme."""
        try:
            await self._ensure_connection()
            
            pattern = f"prompt_search:*:{theme}"
            keys = await self.redis_client.keys(pattern)
            
            if keys:
                await self.redis_client.delete(*keys)
                self.log_info("Invalidated theme cache", theme=theme, keys_count=len(keys))
            
        except Exception as e:
            self.log_error("Failed to invalidate theme cache", theme=theme, error=str(e))
    
    async def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        try:
            await self._ensure_connection()
            
            info = await self.redis_client.info()
            
            return {
                "used_memory": info.get("used_memory_human", "N/A"),
                "connected_clients": info.get("connected_clients", 0),
                "total_commands_processed": info.get("total_commands_processed", 0),
                "keyspace_hits": info.get("keyspace_hits", 0),
                "keyspace_misses": info.get("keyspace_misses", 0),
                "uptime_in_seconds": info.get("uptime_in_seconds", 0)
            }
            
        except Exception as e:
            self.log_error("Failed to get cache stats", error=str(e))
            return {"error": str(e)}
    
    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on the cache service."""
        try:
            await self._ensure_connection()
            
            test_key = "health_check_test"
            test_value = {"timestamp": datetime.utcnow().isoformat()}
            
            await self.set(test_key, test_value, ttl=10)
            retrieved_value = await self.get(test_key)
            await self.delete(test_key)
            
            if retrieved_value == test_value:
                return {
                    "status": "healthy",
                    "timestamp": datetime.utcnow().isoformat()
                }
            else:
                return {
                    "status": "unhealthy",
                    "error": "Cache read/write test failed",
                    "timestamp": datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            self.log_error("Cache health check failed", error=str(e))
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            }
    
    async def close(self) -> None:
        """Close Redis connection."""
        if self.redis_client:
            try:
                await self.redis_client.close()
                self.log_info("Redis connection closed")
            except Exception as e:
                self.log_error("Error closing Redis connection", error=str(e))
            finally:
                self.redis_client = None


cache_service = CacheService()
