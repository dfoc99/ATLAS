from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse
from .service import stories,item,HackerNewsError


hackernews_mcp=FastMCP("Hacker News Tools")
@hackernews_mcp.tool
async def get_hackernews_stories(kind:str="new",limit:int=10):
    """Get new, top, best, Ask HN, or Show HN stories."""
    return await stories(kind,limit)
@hackernews_mcp.tool
async def get_hackernews_item(item_id:int):
    """Retrieve a Hacker News story or comment by ID."""
    return await item(item_id)
@hackernews_mcp.custom_route("/api/hackernews/stories",methods=["GET"])
async def route(request:Request):
 try:
  p=request.query_params;return JSONResponse(await stories(p.get("kind","new"),int(p.get("limit","10"))))
 except ValueError as e:return JSONResponse({"error":str(e)},status_code=400)
 except HackerNewsError as e:return JSONResponse({"error":str(e)},status_code=502)
 except Exception:return JSONResponse({"error":"Unexpected server error."},status_code=500)
