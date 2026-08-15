from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse
from .service import search,post,RedditError,RedditConfigError

reddit_mcp=FastMCP("Reddit Tools")
@reddit_mcp.tool
async def search_reddit_posts(query:str,subreddit:str|None=None,limit:int=10):
    """Search Reddit posts; OAuth access token required."""
    return await search(query,subreddit,limit)
@reddit_mcp.tool
async def get_reddit_post(post_id:str):
    """Retrieve a Reddit post and comments; OAuth access token required."""
    return await post(post_id)
@reddit_mcp.custom_route("/api/reddit/search",methods=["GET"])
async def route(request:Request):
 try:
  p=request.query_params;return JSONResponse(await search(p.get("query",""),p.get("subreddit"),int(p.get("limit","10"))))
 except (ValueError,RedditConfigError) as e:return JSONResponse({"error":str(e)},status_code=400)
 except RedditError as e:return JSONResponse({"error":str(e)},status_code=502)
 except Exception:return JSONResponse({"error":"Unexpected server error."},status_code=500)
