# RAG Reflection Prompt Service - API Documentation

## Overview

The RAG Reflection Prompt Service is a microservice that serves reflective prompts using Retrieval-Augmented Generation (RAG) with vector embeddings. It provides intelligent prompt recommendations based on themes, context, and semantic similarity.

## Base URL

```
http://localhost:8000
```

## Authentication

Currently, no authentication is required. All endpoints are publicly accessible.

## Response Format

All API responses follow a consistent JSON format with proper error handling and structured logging.

## Core Endpoints

### 1. Get Next Prompt

**Endpoint:** `POST /next-prompt`

**Description:** Get the next prompt based on theme and context. This endpoint provides contextual, conversation-like prompt recommendations that build on previous reflections.

**Request Body:**
```json
{
  "theme": "creativity",
  "previous_prompt_id": "prompt_002",
  "context": "working on a novel",
  "max_results": 3
}
```

**Request Schema:**
- `theme` (optional): The reflection theme - if not provided, searches across all themes
  - Type: `string`
  - Values: `"creativity"`, `"mindfulness"`, `"relationships"`, `"career"`, `"personal_growth"`, `"health"`, `"self_reflection"`, `"goal_setting"`, `"motivation"`, `"stress_management"`
- `previous_prompt_id` (optional): ID of the previously used prompt (will be filtered out from results)
  - Type: `string`
- `context` (optional): Additional context about current situation
  - Type: `string`
- `max_results` (optional): Maximum number of prompts to return
  - Type: `integer`
  - Default: `5`
  - Range: `1-20`

**Response:**
```json
{
  "prompts": [
    {
      "id": "prompt_023",
      "text": "What creative medium have you never tried but always wanted to explore?",
      "theme": "creativity",
      "metadata": {
        "difficulty": "medium",
        "estimated_time": "5-10 minutes"
      },
      "similarity_score": 0.85,
      "created_at": "2024-01-01T00:00:00",
      "updated_at": "2024-01-01T00:00:00"
    }
  ],
  "total_count": 1,
  "query_info": {
    "theme": "creativity",
    "similarity_threshold": 0.7,
    "search_method": "semantic_search",
    "query_text": "theme: creativity context: working on a novel follow-up prompt",
    "max_results": 3
  }
}
```

**Example Usage:**
```bash
# Minimal usage - searches across all themes
curl -X POST "http://localhost:8000/next-prompt" \
  -H "Content-Type: application/json" \
  -d '{
    "max_results": 2
  }'

# With specific theme
curl -X POST "http://localhost:8000/next-prompt" \
  -H "Content-Type: application/json" \
  -d '{
    "theme": "creativity",
    "max_results": 2
  }'

# With previous prompt (will be filtered out from results)
curl -X POST "http://localhost:8000/next-prompt" \
  -H "Content-Type: application/json" \
  -d '{
    "theme": "creativity",
    "previous_prompt_id": "prompt_002",
    "context": "I just reflected on my creative flow states",
    "max_results": 2
  }'
```

**Key Features:**
- ✅ **No theme required**: Searches across all themes when theme is not specified
- ✅ **Optional theme**: Provides focused results when theme is specified
- ✅ **No context required**: Works with just max_results
- ✅ **Previous prompt filtering**: Automatically excludes the previous prompt from results
- ✅ **Optional context**: Context is optional and enhances results when provided
- ✅ **Smart caching**: Different parameters create separate cache entries

### 2. Search Prompts

**Endpoint:** `POST /search-prompts`

**Description:** Search for prompts using semantic search based on a query string. This endpoint finds prompts that are semantically similar to your search query.

**Request Body:**
```json
{
  "query": "creativity and flow states",
  "theme": "creativity",
  "max_results": 5
}
```

**Request Schema:**
- `query` (required): Search query text
  - Type: `string`
- `theme` (optional): Filter by specific theme
  - Type: `string`
  - Values: Same as next-prompt endpoint
- `max_results` (optional): Maximum number of prompts to return
  - Type: `integer`
  - Default: `10`
  - Range: `1-20`

**Response:**
```json
{
  "prompts": [
    {
      "id": "prompt_012",
      "text": "Describe a time when you felt completely in flow. What were you doing and how did it feel?",
      "theme": "creativity",
      "metadata": {
        "difficulty": "easy",
        "estimated_time": "3-5 minutes"
      },
      "similarity_score": 0.92,
      "created_at": "2024-01-01T00:00:00",
      "updated_at": "2024-01-01T00:00:00"
    }
  ],
  "total_count": 1,
  "query_info": {
    "query": "creativity and flow states",
    "theme": "creativity",
    "search_method": "semantic_search",
    "similarity_threshold": 0.7,
    "max_results": 5
  }
}
```

**Example Usage:**
```bash
curl -X POST "http://localhost:8000/search-prompts" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "mindfulness and stress relief",
    "theme": "mindfulness",
    "max_results": 3
  }'
```

### 3. Get Seed Prompts

**Endpoint:** `POST /seed-prompts`

**Description:** Get initial seed prompts for a theme. This endpoint provides random prompts to start a reflection session.

**Request Body:**
```json
{
  "theme": "mindfulness",
  "count": 3
}
```

**Request Schema:**
- `theme` (required): The reflection theme
  - Type: `string`
  - Values: Same as next-prompt endpoint
- `count` (optional): Number of prompts to return
  - Type: `integer`
  - Default: `5`
  - Range: `1-20`

**Response:**
```json
{
  "prompts": [
    {
      "id": "prompt_001",
      "text": "What is one thing you're grateful for today that you might have overlooked yesterday?",
      "theme": "mindfulness",
      "metadata": {
        "difficulty": "easy",
        "estimated_time": "2-3 minutes"
      },
      "similarity_score": null,
      "created_at": "2024-01-01T00:00:00",
      "updated_at": "2024-01-01T00:00:00"
    }
  ],
  "total_count": 1,
  "query_info": {
    "theme": "mindfulness",
    "search_method": "theme_based",
    "purpose": "seed_prompts"
  }
}
```

**Example Usage:**
```bash
curl -X POST "http://localhost:8000/seed-prompts" \
  -H "Content-Type: application/json" \
  -d '{
    "theme": "gratitude",
    "count": 4
  }'
```

### 4. Get Prompt by ID

**Endpoint:** `GET /prompts/{prompt_id}`

**Description:** Retrieve a specific prompt by its ID.

**Path Parameters:**
- `prompt_id` (required): The unique identifier of the prompt
  - Type: `string`

**Response:**
```json
{
  "prompts": [
    {
      "id": "prompt_002",
      "text": "Describe a moment this week when you felt truly creative. What sparked that feeling?",
      "theme": "creativity",
      "metadata": {
        "difficulty": "medium",
        "estimated_time": "5-7 minutes"
      },
      "similarity_score": null,
      "created_at": "2024-01-01T00:00:00",
      "updated_at": "2024-01-01T00:00:00"
    }
  ],
  "total_count": 1,
  "query_info": {
    "prompt_id": "prompt_002"
  }
}
```

**Example Usage:**
```bash
curl "http://localhost:8000/prompts/prompt_002"
```

## Utility Endpoints

### 5. Health Check

**Endpoint:** `GET /health`

**Description:** Check the health status of the service and its dependencies.

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-01T12:00:00.000000",
  "version": "1.0.0",
  "services": {
    "cache": "healthy",
    "vector_store": "healthy",
    "embedding": "healthy"
  }
}
```

### 6. Service Statistics

**Endpoint:** `GET /stats`

**Description:** Get detailed statistics about the service performance and usage.

**Response:**
```json
{
  "rag_service": {
    "similarity_threshold": 0.7,
    "top_k_results": 10
  },
  "embedding_service": {
    "model": "text-embedding-ada-002",
    "total_embeddings_generated": 150
  },
  "vector_store": {
    "total_vectors": 25,
    "dimension": 1536,
    "index_name": "reflection-prompts"
  },
  "cache": {
    "used_memory": "2.5M",
    "connected_clients": 1,
    "keyspace_hits": 45,
    "keyspace_misses": 12
  },
  "timestamp": "2024-01-01T12:00:00.000000"
}
```

### 7. Generate Embedding

**Endpoint:** `POST /embedding`

**Description:** Generate an embedding vector for a given text (utility endpoint).

**Request Body:**
```json
{
  "text": "What makes you feel most creative?"
}
```

**Response:**
```json
{
  "embedding": [0.1, -0.2, 0.3, ...],
  "model": "text-embedding-ada-002",
  "usage": {
    "total_tokens": 1536
  }
}
```

## Admin Endpoints

### 8. Load Prompts

**Endpoint:** `POST /admin/load-prompts`

**Description:** Load prompts from provided data (admin endpoint).

**Request Body:**
```json
[
  {
    "id": "prompt_001",
    "text": "What is one thing you're grateful for today?",
    "theme": "gratitude",
    "metadata": {
      "difficulty": "easy",
      "estimated_time": "2-3 minutes"
    }
  }
]
```

### 9. Add Single Prompt

**Endpoint:** `POST /admin/add-prompt`

**Description:** Add a single prompt to the system (admin endpoint).

**Request Body:**
```json
{
  "id": "prompt_026",
  "text": "What's one small change you could make today to improve your well-being?",
  "theme": "health",
  "metadata": {
    "difficulty": "easy",
    "estimated_time": "3-5 minutes"
  }
}
```

### 10. Update Prompt

**Endpoint:** `PUT /admin/prompts/{prompt_id}`

**Description:** Update an existing prompt (admin endpoint).

**Path Parameters:**
- `prompt_id` (required): The ID of the prompt to update

**Request Body:**
```json
{
  "text": "Updated prompt text",
  "theme": "mindfulness",
  "metadata": {
    "difficulty": "medium",
    "estimated_time": "5-7 minutes"
  }
}
```

### 11. Delete Prompt

**Endpoint:** `DELETE /admin/prompts/{prompt_id}`

**Description:** Delete a prompt from the system (admin endpoint).

**Path Parameters:**
- `prompt_id` (required): The ID of the prompt to delete

### 12. Clear Cache

**Endpoint:** `DELETE /admin/cache`

**Description:** Clear cache entries matching a pattern (admin endpoint).

**Query Parameters:**
- `pattern` (optional): Cache key pattern to match
  - Type: `string`
  - Default: `"*"` (clears all cache)

**Example Usage:**
```bash
# Clear all cache
curl -X DELETE "http://localhost:8000/admin/cache"

# Clear only next-prompt cache
curl -X DELETE "http://localhost:8000/admin/cache?pattern=next_prompt:*"

# Clear only search cache
curl -X DELETE "http://localhost:8000/admin/cache?pattern=search:*"
```

**Response:**
```json
{
  "success": true,
  "pattern": "next_prompt:*",
  "message": "Cache cleared for pattern: next_prompt:*"
}
```

## Error Handling

### Error Response Format

All errors follow a consistent format:

```json
{
  "error": "Error message",
  "detail": "Detailed error description",
  "request_id": "uuid-request-id"
}
```

### Common HTTP Status Codes

- `200 OK`: Request successful
- `400 Bad Request`: Invalid request parameters
- `404 Not Found`: Resource not found
- `422 Unprocessable Entity`: Validation error
- `500 Internal Server Error`: Server error

### Example Error Responses

**Validation Error (422):**
```json
{
  "error": "Validation error",
  "detail": "[{'type': 'missing', 'loc': ['body', 'theme'], 'msg': 'Field required', 'input': {}}]",
  "request_id": "123e4567-e89b-12d3-a456-426614174000"
}
```

**Not Found Error (404):**
```json
{
  "error": "Prompt with ID prompt_999 not found",
  "detail": "The requested prompt does not exist",
  "request_id": "123e4567-e89b-12d3-a456-426614174000"
}
```

## Caching

The service uses Redis for caching to improve performance:

### Cache Keys

- **Next Prompt**: `next_prompt:{theme}:{context_hash}:{previous_prompt_hash}:{max_results}`
- **Search**: `search:{query_hash}:{theme}:{max_results}`
- **Seed Prompts**: `seed_prompts:{theme}:{count}`
- **Individual Prompts**: `prompt:{prompt_id}`

### Cache Behavior

- Cache TTL: 300 seconds (5 minutes) by default
- Different `max_results` values create separate cache entries
- Cache can be cleared by pattern using the admin endpoint
- Cache misses are handled gracefully without errors

## Rate Limiting

Currently, no rate limiting is implemented. Consider implementing rate limiting for production use.

## Best Practices

### 1. Using Next-Prompt API

**For Conversation Flow:**
```bash
# Start with seed prompts
POST /seed-prompts {"theme": "creativity", "count": 3}

# Continue with next-prompt using previous prompt ID
POST /next-prompt {
  "theme": "creativity",
  "previous_prompt_id": "prompt_012",
  "context": "I just reflected on flow states",
  "max_results": 1
}
```

### 2. Using Search API

**For Specific Topics:**
```bash
# Search for specific concepts
POST /search-prompts {
  "query": "stress management techniques",
  "theme": "mindfulness",
  "max_results": 5
}
```

### 3. Cache Management

**For Testing:**
```bash
# Clear cache before testing
DELETE /admin/cache?pattern=*

# Test different max_results values
POST /next-prompt {"theme": "creativity", "max_results": 2}
POST /next-prompt {"theme": "creativity", "max_results": 5}
```

## API Differences

### Next-Prompt vs Search-Prompts

| Feature | Next-Prompt | Search-Prompts |
|---------|-------------|----------------|
| **Purpose** | Continue conversation flow | Find specific topics |
| **Input** | Optional Theme + Context + Previous | Query text + Optional Theme |
| **Output** | Contextual next steps | Semantically similar prompts |
| **Use Case** | Progressive reflection | Topic exploration |

### Theme Usage Strategies

| Approach | When to Use | Benefits | Example |
|----------|-------------|----------|---------|
| **No Theme** | Exploring, discovering, open-ended reflection | Cross-theme insights, unexpected connections | `{"max_results": 3}` |
| **With Theme** | Focused reflection, specific area of interest | Targeted results, faster search | `{"theme": "mindfulness", "max_results": 3}` |

### Seed-Prompts vs Next-Prompt

| Feature | Seed-Prompts | Next-Prompt |
|---------|--------------|-------------|
| **Purpose** | Start reflection session | Continue reflection |
| **Input** | Theme + Count | Theme + Context + Previous |
| **Output** | Random theme prompts | Contextual next steps |
| **Use Case** | Initial exploration | Guided journey |

## Examples

### Complete Reflection Session

```bash
# 1. Start with seed prompts
curl -X POST "http://localhost:8000/seed-prompts" \
  -H "Content-Type: application/json" \
  -d '{"theme": "mindfulness", "count": 2}'

# Response: Get 2 random mindfulness prompts

# 2. Pick one and reflect on it (e.g., prompt_001)

# 3. Get next prompt based on previous reflection
curl -X POST "http://localhost:8000/next-prompt" \
  -H "Content-Type: application/json" \
  -d '{
    "theme": "mindfulness",
    "previous_prompt_id": "prompt_001",
    "context": "I reflected on gratitude and feel more appreciative",
    "max_results": 1
  }'

# 4. Continue the conversation
curl -X POST "http://localhost:8000/next-prompt" \
  -H "Content-Type: application/json" \
  -d '{
    "theme": "mindfulness",
    "previous_prompt_id": "prompt_008",
    "context": "I thought about people who impacted my life",
    "max_results": 1
  }'
```

### Search and Explore

```bash
# 1. Search for specific topics
curl -X POST "http://localhost:8000/search-prompts" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "creative writing and inspiration",
    "theme": "creativity",
    "max_results": 3
  }'

# 2. Get more specific results
curl -X POST "http://localhost:8000/search-prompts" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "overcoming writer's block",
    "max_results": 5
  }'
```