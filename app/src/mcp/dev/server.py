from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse
from .service import search,get_article,DevValidationError,DevError

dev_mcp=FastMCP("DEV Community Tools")

@dev_mcp.tool
async def search_dev_articles(query:str,per_page:int=10,page:int=1,top:int|None=None):
    """Search DEV/Forem articles."""
    return await search(query,per_page,page,top)


@dev_mcp.tool
async def get_dev_article(article_id:int|None=None,username:str|None=None,slug:str|None=None):
    """Retrieve a DEV article including Markdown/HTML content."""
    return await get_article(article_id,username,slug)


@dev_mcp.custom_route("/api/dev/search",methods=["GET"])
async def route(request:Request):
    try:
     p=request.query_params;return JSONResponse(await search(p.get("query",""),int(p.get("per_page","10")),int(p.get("page","1")),int(p["top"]) if "top" in p else None))
    except DevValidationError as e:return JSONResponse({"error":str(e)},status_code=400)
    except DevError as e:return JSONResponse({"error":str(e)},status_code=502)
    except ValueError:return JSONResponse({"error":"Numeric parameters are invalid."},status_code=400)
    except Exception:return JSONResponse({"error":"Unexpected server error."},status_code=500)
