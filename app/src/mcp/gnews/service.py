import os,httpx
BASE="https://gnews.io/api/v4"
class GNewsError(Exception):pass
class GNewsValidationError(GNewsError):pass
def key():
 if not os.getenv("GNEWS_API_KEY"):raise GNewsValidationError("GNEWS_API_KEY is not configured.")
 return os.environ["GNEWS_API_KEY"]
async def req(endpoint,p):
 try:
  async with httpx.AsyncClient(base_url=BASE,timeout=15) as c:r=await c.get(endpoint,params={**p,"apikey":key()});r.raise_for_status();return r.json()
 except httpx.HTTPStatusError as e:raise GNewsError(f"GNews API returned HTTP {e.response.status_code}.") from e
 except httpx.HTTPError as e:raise GNewsError("GNews API request failed.") from e
def norm(d):return {"total_articles":d.get("totalArticles"),"results":[{"id":a.get("id"),"title":a.get("title"),"description":a.get("description"),"content":a.get("content"),"url":a.get("url"),"image":a.get("image"),"published_at":a.get("publishedAt"),"lang":a.get("lang"),"source":a.get("source")} for a in d.get("articles",[])]}
async def search(query,lang="en",country=None,max_results=10,sortby="relevance",from_date=None,to_date=None):
 if not query.strip():raise GNewsValidationError("query must be non-empty.")
 if not 1<=max_results<=10:raise GNewsValidationError("max_results must be 1..10.")
 if sortby not in {"relevance","publishedAt"}:raise GNewsValidationError("sortby must be relevance or publishedAt.")
 p={"q":query.strip(),"lang":lang,"max":max_results,"sortby":sortby};p.update({k:v for k,v in {"country":country,"from":from_date,"to":to_date}.items() if v})
 return {"source":"GNews","query":query.strip(),**norm(await req("/search",p))}
async def top_headlines(category="technology",lang="en",country=None,max_results=10):
 if category not in {"general","world","nation","business","technology","entertainment","sports","science","health"}:raise GNewsValidationError("Unsupported category.")
 if not 1<=max_results<=10:raise GNewsValidationError("max_results must be 1..10.")
 p={"category":category,"lang":lang,"max":max_results};p.update({"country":country} if country else {})
 return {"source":"GNews","category":category,**norm(await req("/top-headlines",p))}
