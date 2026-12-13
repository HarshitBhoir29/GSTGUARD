import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

async def drop_drafts():
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    db = client.gstguard
    await db.draft_3b.drop()
    await db.gst_reconciliation_reports.drop()
    print("Dropped draft_3b and reports!")

asyncio.run(drop_drafts())
