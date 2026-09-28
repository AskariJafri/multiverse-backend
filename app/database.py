"""
MongoDB Database Connection Manager
"""
import os
from motor.motor_asyncio import AsyncIOMotorClient
from typing import Optional

class MongoDBManager:
    """MongoDB connection manager for async operations"""
    
    def __init__(self):
        self.client: Optional[AsyncIOMotorClient] = None
        self.database = None
        self._mongodb_url = os.getenv(
            "MONGODB_URL", 
            "mongodb://admin:password123@localhost:27017/multiverse?authSource=admin" # TODO: move it to env later
        )
        self._database_name = os.getenv("DATABASE_NAME", "multiverse")
    
    async def connect(self):
        """Create database connection"""
        try:
            self.client = AsyncIOMotorClient(self._mongodb_url)
            self.database = self.client[self._database_name]
            
            # Test the connection
            await self.client.admin.command('ping')
            print("✅ Connected to MongoDB successfully!")
            return True
            
        except Exception as e:
            print(f"❌ Failed to connect to MongoDB: {e}")
            raise e
    
    async def close(self):
        """Close database connection"""
        if self.client:
            self.client.close()
            print("🔌 Disconnected from MongoDB")
    
    def get_database(self):
        """Get database instance"""
        if not self.database:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self.database
    
    def get_collection(self, collection_name: str):
        """Get a specific collection"""
        database = self.get_database()
        return database[collection_name]
    
    async def ping(self) -> bool:
        """Check if connection is alive"""
        try:
            if self.client:
                await self.client.admin.command('ping')
                return True
        except Exception:
            return False
        return False

# Global instance
mongodb_manager = MongoDBManager()

# Dependency function for FastAPI
async def get_database():
    """FastAPI dependency to get database instance"""
    return mongodb_manager.get_database()

async def get_collection(collection_name: str):
    """FastAPI dependency to get specific collection"""
    return mongodb_manager.get_collection(collection_name)