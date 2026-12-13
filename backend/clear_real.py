import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

async def drop_all():
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    db = client.gstguard
    await db.clients.drop()
    await db.dashboard_stats.drop()
    await db.reminders.drop()
    print("Database cleared the right one!")

asyncio.run(drop_all())
