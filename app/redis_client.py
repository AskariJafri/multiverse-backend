"""
Redis Connection Manager
"""
import os
import json
from typing import Optional, Any, Union
import redis.asyncio as redis

class RedisManager:
    """Redis connection manager for async operations"""
    
    def __init__(self):
        self.client: Optional[redis.Redis] = None
        self._redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        self._is_connected = False
    
    async def connect(self):
        """Create Redis connection"""
        try:
            self.client = redis.from_url(
                self._redis_url, 
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5
            )
            
            # Test the connection
            await self.client.ping()
            self._is_connected = True
            print("✅ Connected to Redis successfully!")
            return True
            
        except Exception as e:
            print(f"⚠️  Redis connection failed: {e}")
            print("📝 App will continue without Redis caching")
            self.client = None
            self._is_connected = False
            return False
    
    async def close(self):
        """Close Redis connection"""
        if self.client:
            await self.client.close()
            self._is_connected = False
            print("🔌 Disconnected from Redis")
    
    def get_client(self):
        """Get Redis client instance"""
        return self.client if self._is_connected else None
    
    async def ping(self) -> bool:
        """Check if connection is alive"""
        try:
            if self.client and self._is_connected:
                await self.client.ping()
                return True
        except Exception:
            self._is_connected = False
            return False
        return False
    
    # Cache operations
    async def set(self, key: str, value: Any, expire: int = 300) -> bool:
        """Set a value in cache with expiration (default 5 minutes)"""
        if not self._is_connected or not self.client:
            return False
        
        try:
            if isinstance(value, (dict, list)):
                value = json.dumps(value)
            elif not isinstance(value, str):
                value = str(value)
            
            await self.client.setex(key, expire, value)
            return True
        except Exception as e:
            print(f"Redis SET error: {e}")
            return False
    
    async def get(self, key: str, json_decode: bool = True) -> Optional[Any]:
        """Get a value from cache"""
        if not self._is_connected or not self.client:
            return None
        
        try:
            value = await self.client.get(key)
            if value and json_decode:
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    return value
            return value
        except Exception as e:
            print(f"Redis GET error: {e}")
            return None
    
    async def delete(self, key: str) -> bool:
        """Delete a key from cache"""
        if not self._is_connected or not self.client:
            return False
        
        try:
            result = await self.client.delete(key)
            return bool(result)
        except Exception as e:
            print(f"Redis DELETE error: {e}")
            return False
    
    async def exists(self, key: str) -> bool:
        """Check if key exists in cache"""
        if not self._is_connected or not self.client:
            return False
        
        try:
            result = await self.client.exists(key)
            return bool(result)
        except Exception as e:
            print(f"Redis EXISTS error: {e}")
            return False
    
    async def set_hash(self, key: str, mapping: dict, expire: int = 300) -> bool:
        """Set a hash in Redis"""
        if not self._is_connected or not self.client:
            return False
        
        try:
            await self.client.hset(key, mapping=mapping)
            await self.client.expire(key, expire)
            return True
        except Exception as e:
            print(f"Redis HSET error: {e}")
            return False
    
    async def get_hash(self, key: str) -> Optional[dict]:
        """Get a hash from Redis"""
        if not self._is_connected or not self.client:
            return None
        
        try:
            result = await self.client.hgetall(key)
            return dict(result) if result else None
        except Exception as e:
            print(f"Redis HGETALL error: {e}")
            return None
    
    async def increment(self, key: str, amount: int = 1) -> Optional[int]:
        """Increment a counter"""
        if not self._is_connected or not self.client:
            return None
        
        try:
            result = await self.client.incrby(key, amount)
            return result
        except Exception as e:
            print(f"Redis INCR error: {e}")
            return None

# Global instance
redis_manager = RedisManager()

# Dependency function for FastAPI
async def get_redis():
    """FastAPI dependency to get Redis client"""
    return redis_manager.get_client()

# Utility functions for common caching patterns
async def cache_user(user_id: str, user_data: dict, expire: int = 300):
    """Cache user data"""
    return await redis_manager.set(f"user:{user_id}", user_data, expire)

async def get_cached_user(user_id: str):
    """Get cached user data"""
    return await redis_manager.get(f"user:{user_id}")

async def invalidate_user_cache(user_id: str):
    """Remove user from cache"""
    return await redis_manager.delete(f"user:{user_id}")