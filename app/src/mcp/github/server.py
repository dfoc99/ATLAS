from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse
from .service import search,get_file,GitHubValidationError,GitHubError

github_mcp=FastMCP("GitHub Tools")
@github_mcp.tool
async def search_github_repositories(query:str,language:str|None=None,sort:str="best-match",per_page:int=10):
    """Search GitHub repositories for projects and documentation."""
    return await search(query,language,sort,per_page)
@github_mcp.tool
async def get_github_file(owner:str,repo:str,path:str,ref:str|None=None):
    """Retrieve a GitHub file or directory, including Markdown documentation."""
    return await get_file(owner,repo,path,ref)
@github_mcp.custom_route("/api/github/search",methods=["GET"])
async def route(request:Request):
 try:
  p=request.query_params;return JSONResponse(await search(p.get("query",""),p.get("language"),p.get("sort","best-match"),int(p.get("per_page","10"))))
 except GitHubValidationError as e:return JSONResponse({"error":str(e)},status_code=400)
 except GitHubError as e:return JSONResponse({"error":str(e)},status_code=502)
 except ValueError:return JSONResponse({"error":"per_page must be an integer."},status_code=400)
 except Exception:return JSONResponse({"error":"Unexpected server error."},status_code=500)
