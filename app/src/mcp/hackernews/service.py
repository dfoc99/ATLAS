import httpx
BASE="https://hacker-news.firebaseio.com/v0"
class HackerNewsError(Exception):pass
async def get(path):
 try:
  async with httpx.AsyncClient(base_url=BASE,timeout=15) as c:r=await c.get(path);r.raise_for_status();return r.json()
 except httpx.HTTPError as e:raise HackerNewsError("Hacker News API request failed.") from e
async def stories(kind="new",limit=10):
 if kind not in {"new","top","best","ask","show"}:raise ValueError("kind must be new, top, best, ask, or show.")
 if not 1<=limit<=30:raise ValueError("limit must be 1..30.")
 ids=await get(f"/{kind}stories.json");return {"source":"Hacker News","kind":kind,"results":[x for x in [await get(f"/item/{i}.json") for i in ids[:limit]] if x]}
async def item(item_id):
 if item_id<=0:raise ValueError("item_id must be positive.")
 return {"source":"Hacker News","item":await get(f"/item/{item_id}.json")}
