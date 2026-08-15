import os,httpx
BASE=os.getenv("REDDIT_BASE_URL","https://oauth.reddit.com")
class RedditError(Exception):pass
class RedditConfigError(RedditError):pass
def headers():
 token=os.getenv("REDDIT_ACCESS_TOKEN")
 if not token:raise RedditConfigError("REDDIT_ACCESS_TOKEN is not configured.")
 return {"Authorization":f"Bearer {token}","User-Agent":os.getenv("REDDIT_USER_AGENT","technical-content-mcp/0.3.0")}
async def search(query,subreddit=None,limit=10):
 if not query.strip():raise ValueError("query must be non-empty.")
 if not 1<=limit<=25:raise ValueError("limit must be 1..25.")
 p={"q":query,"limit":limit,"sort":"relevance","t":"all","raw_json":1,"restrict_sr":"true" if subreddit else "false"};path=f"/r/{subreddit}/search" if subreddit else "/search"
 try:
  async with httpx.AsyncClient(base_url=BASE,timeout=20,headers=headers()) as c:r=await c.get(path,params=p);r.raise_for_status();d=r.json()
 except httpx.HTTPStatusError as e:raise RedditError(f"Reddit API returned HTTP {e.response.status_code}.") from e
 except httpx.HTTPError as e:raise RedditError("Reddit API request failed.") from e
 return {"source":"Reddit","query":query,"results":[x.get("data") for x in (d.get("data") or {}).get("children",[])]}
async def post(post_id):
 if not post_id.strip():raise ValueError("post_id must be non-empty.")
 try:
  async with httpx.AsyncClient(base_url=BASE,timeout=20,headers=headers()) as c:r=await c.get(f"/comments/{post_id}",params={"raw_json":1,"limit":20});r.raise_for_status();d=r.json()
 except httpx.HTTPError as e:raise RedditError("Reddit API request failed.") from e
 return {"source":"Reddit","post_and_comments":d}
