import asyncio
import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from app.services.etl_service import etl_service
from app.logging_config import configure_logging, get_logger


async def load_sample_data():
    """Load sample prompts from the JSON file."""
    configure_logging()
    logger = get_logger(__name__)
    
    try:
        data_file = Path(__file__).parent.parent / "data" / "sample_prompts.json"
        
        if not data_file.exists():
            logger.error("Sample data file not found", file_path=str(data_file))
            return False
        
        logger.info("Loading sample prompts", file_path=str(data_file))
        
        result = await etl_service.process_prompts_from_file(str(data_file))
        
        logger.info("Sample data loaded successfully", **result)
        return True
        
    except Exception as e:
        logger.error("Failed to load sample data", error=str(e))
        return False
    finally:
        try:
            from app.services.embedding_service import embedding_service
            from app.services.vector_store_service import vector_store_service
            from app.services.cache_service import cache_service
            
            await embedding_service.close()
            await vector_store_service.close()
            await cache_service.close()
            
            await asyncio.sleep(0.1)
        except Exception as e:
            logger.error("Error during cleanup", error=str(e))


async def main():
    """Main function."""
    success = await load_sample_data()
    
    if success:
        print("Sample data loaded successfully!")
        sys.exit(0)
    else:
        print("Failed to load sample data!")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
