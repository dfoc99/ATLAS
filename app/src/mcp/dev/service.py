import os,httpx
BASE="https://dev.to/api"
class DevError(Exception):pass
class DevValidationError(DevError):pass
def h():
    x={
        "Accept":"application/json",
        "User-Agent":"technical-content-mcp/0.3.0"
    }
    if os.getenv("DEV_API_KEY"):
        x["api-key"]=os.environ["DEV_API_KEY"]
    return x


async def search(query,per_page=10,page=1,top=None):
    if not isinstance(query,str) or not query.strip():
        raise DevValidationError("query must be non-empty.")
    if not 1<=per_page<=50 or page<1:
        raise DevValidationError("invalid pagination.")
    
    p={
        "q":query.strip(),
        "per_page":per_page,
        "page":page
    }
    p.update({"top":top} if top is not None else {})
    
    try:
        async with httpx.AsyncClient(timeout=20,headers=h()) as c:
            r=await c.get(f"{BASE}/articles/search",params=p)
            r.raise_for_status()
            d=r.json()
    except httpx.HTTPError as e:
        raise DevError("DEV API request failed.") from e
    
    return {
        "source":"DEV Community",
        "query":query,
        "results":[
            {k:a.get(k) for k in ("id","title","description","url","published_at","tag_list","reading_time_minutes","positive_reactions_count","user")
            } for a in d]
        }



async def get_article(article_id=None,username=None,slug=None):
    if article_id is None and not(username and slug):
        raise DevValidationError("Provide article_id or username and slug.")
    
    path=f"/articles/{article_id}" if article_id is not None else f"/articles/{username}/{slug}"
    
    try:
        async with httpx.AsyncClient(timeout=20,headers=h()) as c:r=await c.get(BASE+path);r.raise_for_status();a=r.json()
    except httpx.HTTPError as e:
        raise DevError("DEV API request failed.") from e
    
    return {"source":"DEV Community","id":a.get("id"),"title":a.get("title"),"description":a.get("description"),"url":a.get("url"),"published_at":a.get("published_at"),"tags":a.get("tag_list",[]),"author":a.get("user"),"content_markdown":a.get("body_markdown"),"content_html":a.get("body_html")}
