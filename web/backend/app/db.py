"""MongoDB connection. Tests replace `db` and `media_bucket` with in-memory fakes."""
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket

from .config import settings

client = AsyncIOMotorClient(settings.mongo_url)
db = client[settings.db_name]
media_bucket = AsyncIOMotorGridFSBucket(db, bucket_name="generated_media")


async def create_indexes(database) -> None:
    await database.users.create_index("email", unique=True)
    await database.users.create_index("stripe_customer_id")
    await database.characters.create_index([("owner_id", 1), ("created_at", 1)])
    await database.images.create_index("id", unique=True)
    await database.photos.create_index([("character_id", 1), ("created_at", -1)])
    await database.videos.create_index([("character_id", 1), ("created_at", -1)])
    await database.usage.create_index([("user_id", 1), ("period", 1)], unique=True)
    await database.blog_posts.create_index("id", unique=True)
    await database.blog_posts.create_index([("status", 1), ("published_at", -1)])
    await database.blog_posts.create_index("image_id")
