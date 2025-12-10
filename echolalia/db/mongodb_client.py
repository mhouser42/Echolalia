import motor.motor_asyncio
import logging
from typing import Dict, List, Any, Optional
import asyncio

logger = logging.getLogger('MongoDB')


class MongoDBClient:
    """
    Handler for MongoDB database operations.
    """

    def __init__(self, connection_string: str, db_name: str = "echolalia_db"):
        """
        Initialize the MongoDB handler.

        Args:
            connection_string: MongoDB connection string
            db_name: Name of the database to use
        """
        self.client = motor.motor_asyncio.AsyncIOMotorClient(connection_string)
        self.db = self.client[db_name]
        self.users = self.db.users
        self.fears = self.db.fears
        self.fear_entities = self.db.fear_entities
        self.magnus_transcripts = self.db.magnus_transcripts
        self.tags = self.db.tags
        self.indexes_created = False
        logger.info(f"MongoDB handler initialized with database: {db_name}")

    async def create_indexes(self):
        """Create necessary indexes for performance."""
        if self.indexes_created:
            return

        await self.users.create_index("user_id", unique=True)
        await self.fears.create_index("name")
        await self.fears.create_index("fear_entity")
        await self.fear_entities.create_index("name", unique=True)
        await self.magnus_transcripts.create_index("filename", unique=True)
        await self.tags.create_index("name")

        self.indexes_created = True
        logger.info("MongoDB indexes created")

    async def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a user document by their Discord user ID.

        Args:
            user_id: The Discord user ID

        Returns:
            User document or None if not found
        """
        return await self.users.find_one({"user_id": user_id})

    async def get_users(self) -> List[Dict[str, Any]]:
        """
        Get all user documents.

        Returns:
            List of all user documents
        """
        cursor = self.users.find()
        return await cursor.to_list(length=None)

    async def save_user(self, user_data: Dict[str, Any]) -> bool:
        """
        Save a user document to the database.

        Args:
            user_data: User data dictionary with 'user_id' field

        Returns:
            True if successful
        """
        if "user_id" not in user_data:
            raise ValueError("User data must contain 'user_id' field")

        try:
            await self.users.update_one(
                {"user_id": user_data["user_id"]},
                {"$set": user_data},
                upsert=True
            )
            return True
        except Exception as e:
            logger.error(f"Error saving user {user_data['user_id']}: {str(e)}")
            return False

    async def delete_user(self, user_id: str) -> bool:
        """
        Delete a user document from the database.

        Args:
            user_id: The Discord user ID

        Returns:
            True if successful
        """
        try:
            result = await self.users.delete_one({"user_id": user_id})
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"Error deleting user {user_id}: {str(e)}")
            return False

    async def get_fears(self, query: Dict = None, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get fears matching a query.

        Args:
            query: MongoDB query dict (or None for all)
            limit: Maximum number of fears to return

        Returns:
            List of matching fears
        """
        if query is None:
            query = {}
        cursor = self.fears.find(query).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_fear(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific fear by name.

        Args:
            name: The name of the fear (lowercase with hyphens)

        Returns:
            Fear document or None if not found
        """
        return await self.fears.find_one({"name": name})

    async def get_fear_entity(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get a fear entity by name.

        Args:
            name: The name of the fear entity

        Returns:
            Fear entity document or None if not found
        """
        return await self.fear_entities.find_one({"name": name})

    async def get_fear_entities(self) -> List[Dict[str, Any]]:
        """
        Get all fear entities.

        Returns:
            List of all fear entities
        """
        cursor = self.fear_entities.find()
        return await cursor.to_list(length=None)

    async def get_fears_by_entity(self, entity_name: str) -> List[Dict[str, Any]]:
        """
        Get all fears associated with a specific entity.

        Args:
            entity_name: The name of the fear entity

        Returns:
            List of fears for the specified entity
        """
        cursor = self.fears.find({"fear_entity": entity_name})
        return await cursor.to_list(length=None)

    async def get_transcript(self, filename: str) -> Optional[Dict[str, Any]]:
        """
        Get a Magnus transcript by filename.

        Args:
            filename: The filename of the transcript

        Returns:
            Transcript document or None if not found
        """
        return await self.magnus_transcripts.find_one({"filename": filename})

    async def get_transcripts(self, query: Dict = None, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get transcripts matching a query.

        Args:
            query: MongoDB query dict (or None for all)
            limit: Maximum number of transcripts to return

        Returns:
            List of matching transcripts
        """
        if query is None:
            query = {}
        cursor = self.magnus_transcripts.find(query).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_tags(self, query: Dict = None, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get tags matching a query.

        Args:
            query: MongoDB query dict (or None for all)
            limit: Maximum number of tags to return

        Returns:
            List of matching tags
        """
        if query is None:
            query = {}
        cursor = self.tags.find(query).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_tag(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific tag by name.

        Args:
            name: The name of the tag (lowercase with hyphens)

        Returns:
            Tag document or None if not found
        """
        return await self.tags.find_one({"name": name})

    async def get_all_fears(self) -> List[Dict[str, Any]]:
        """
        Get all fears from the database.

        Returns:
            List of all fear documents
        """
        cursor = self.fears.find()
        return await cursor.to_list(length=None)