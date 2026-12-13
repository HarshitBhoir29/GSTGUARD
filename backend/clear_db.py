import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

async def drop_all():
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    db = client.gstguard_db
    await db.clients.drop()
    await db.dashboard_stats.drop()
    await db.reminders.drop()
    await db.draft_3b.drop()
    print("Database cleared!")

asyncio.run(drop_all())
