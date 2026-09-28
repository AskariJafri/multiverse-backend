"""
FastAPI Application with MongoDB and Redis
"""
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
from contextlib import asynccontextmanager
from bson import ObjectId
from bson.errors import InvalidId

# Import our connection managers
from database import mongodb_manager, get_database
from redis_client import redis_manager, get_redis, cache_user, get_cached_user, invalidate_user_cache

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    
    # Startup
    print("🚀 Starting Multiverse API...")
    
    # Connect to MongoDB
    await mongodb_manager.connect()
    
    # Connect to Redis (optional)
    await redis_manager.connect()
    
    print("✅ All services connected successfully!")
    
    yield
    
    # Shutdown
    print("🛑 Shutting down Multiverse API...")
    await mongodb_manager.close()
    await redis_manager.close()
    print("👋 Goodbye!")

# Create FastAPI app
app = FastAPI(
    title="Multiverse API",
    description="A social media API with MongoDB and Redis",
    version="1.0.0",
    lifespan=lifespan
)

# Pydantic models
class UserCreate(BaseModel):
    name: str
    email: str
    age: Optional[int] = None

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    age: Optional[int] = None

class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    age: Optional[int] = None

# Health check endpoints
@app.get("/")
async def root():
    return {
        "message": "Multiverse API is running! 🏠",
        "version": "1.0.0",
        "status": "healthy"
    }

@app.get("/health")
async def health_check():
    """Check the health of all services"""
    mongodb_status = await mongodb_manager.ping()
    redis_status = await redis_manager.ping()
    
    return {
        "status": "healthy" if mongodb_status else "degraded",
        "services": {
            "mongodb": "connected" if mongodb_status else "disconnected",
            "redis": "connected" if redis_status else "disconnected"
        }
    }

# User CRUD operations
@app.post("/users/", response_model=UserResponse)
async def create_user(user: UserCreate, db=Depends(get_database)):
    """Create a new user"""
    
    # Check if email already exists
    existing_user = await db.users.find_one({"email": user.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Insert user into MongoDB
    user_dict = user.dict()
    result = await db.users.insert_one(user_dict)
    
    if result.inserted_id:
        # Retrieve the created user
        created_user = await db.users.find_one({"_id": result.inserted_id})
        user_response = UserResponse(
            id=str(created_user["_id"]),
            name=created_user["name"],
            email=created_user["email"],
            age=created_user.get("age")
        )
        
        # Cache the new user
        await cache_user(str(result.inserted_id), user_response.dict())
        
        return user_response
    else:
        raise HTTPException(status_code=500, detail="Failed to create user")

@app.get("/users/{user_id}", response_model=UserResponse)
async def get_user(user_id: str, db=Depends(get_database)):
    """Get user by ID with Redis caching"""
    
    # Try to get from Redis cache first
    cached_user = await get_cached_user(user_id)
    if cached_user:
        return UserResponse(**cached_user)
    
    # If not in cache, get from MongoDB
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        if user:
            user_response = UserResponse(
                id=str(user["_id"]),
                name=user["name"],
                email=user["email"],
                age=user.get("age")
            )
            
            # Cache the user data
            await cache_user(user_id, user_response.dict())
            
            return user_response
        else:
            raise HTTPException(status_code=404, detail="User not found")
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid user ID format")

@app.get("/users/")
async def list_users(skip: int = 0, limit: int = 10, db=Depends(get_database)):
    """List users with pagination"""
    
    users = []
    cursor = db.users.find().skip(skip).limit(limit)
    
    async for user in cursor:
        users.append(UserResponse(
            id=str(user["_id"]),
            name=user["name"],
            email=user["email"],
            age=user.get("age")
        ))
    
    # Get total count
    total_count = await db.users.count_documents({})
    
    return {
        "users": users,
        "total": total_count,
        "skip": skip,
        "limit": limit
    }

@app.put("/users/{user_id}", response_model=UserResponse)
async def update_user(user_id: str, user_update: UserUpdate, db=Depends(get_database)):
    """Update user by ID"""
    
    try:
        # Prepare update data (only include non-None values)
        update_data = {k: v for k, v in user_update.dict().items() if v is not None}
        
        if not update_data:
            raise HTTPException(status_code=400, detail="No valid fields to update")
        
        # Check if email is being updated and already exists
        if "email" in update_data:
            existing_user = await db.users.find_one({
                "email": update_data["email"],
                "_id": {"$ne": ObjectId(user_id)}
            })
            if existing_user:
                raise HTTPException(status_code=400, detail="Email already registered")
        
        # Update user in MongoDB
        result = await db.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": update_data}
        )
        
        if result.matched_count:
            # Get updated user
            updated_user = await db.users.find_one({"_id": ObjectId(user_id)})
            user_response = UserResponse(
                id=str(updated_user["_id"]),
                name=updated_user["name"],
                email=updated_user["email"],
                age=updated_user.get("age")
            )
            
            # Update cache
            await cache_user(user_id, user_response.dict())
            
            return user_response
        else:
            raise HTTPException(status_code=404, detail="User not found")
            
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid user ID format")

@app.delete("/users/{user_id}")
async def delete_user(user_id: str, db=Depends(get_database)):
    """Delete user by ID"""
    
    try:
        result = await db.users.delete_one({"_id": ObjectId(user_id)})
        if result.deleted_count:
            # Remove from cache
            await invalidate_user_cache(user_id)
            return {"message": "User deleted successfully"}
        else:
            raise HTTPException(status_code=404, detail="User not found")
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid user ID format")

# Search endpoint
@app.get("/users/search/")
async def search_users(q: str, db=Depends(get_database)):
    """Search users by name or email"""
    
    if len(q) < 2:
        raise HTTPException(status_code=400, detail="Search query must be at least 2 characters")
    
    # Create text index if it doesn't exist (in production, do this during deployment)
    try:
        await db.users.create_index([("name", "text"), ("email", "text")])
    except:
        pass  # Index might already exist
    
    users = []
    cursor = db.users.find({"$text": {"$search": q}}).limit(10)
    
    async for user in cursor:
        users.append(UserResponse(
            id=str(user["_id"]),
            name=user["name"],
            email=user["email"],
            age=user.get("age")
        ))
    
    return {"users": users, "query": q}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)