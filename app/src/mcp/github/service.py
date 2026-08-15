import os,base64,httpx
BASE="https://api.github.com"
class GitHubError(Exception):pass
class GitHubValidationError(GitHubError):pass
def h():
 x={"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"technical-content-mcp/0.3.0"}
 if os.getenv("GITHUB_TOKEN"):x["Authorization"]=f"Bearer {os.environ['GITHUB_TOKEN']}"
 return x
async def get(path,params=None):
 try:
  async with httpx.AsyncClient(base_url=BASE,timeout=20,headers=h()) as c:r=await c.get(path,params=params);r.raise_for_status();return r.json()
 except httpx.HTTPStatusError as e:raise GitHubError(f"GitHub API returned HTTP {e.response.status_code}.") from e
 except httpx.HTTPError as e:raise GitHubError("GitHub API request failed.") from e
async def search(query,language=None,sort="best-match",per_page=10):
 if not query.strip():raise GitHubValidationError("query must be non-empty.")
 if not 1<=per_page<=30:raise GitHubValidationError("per_page must be 1..30.")
 q=query.strip()+(f" language:{language}" if language else "");p={"q":q,"per_page":per_page}
 if sort!="best-match":
  if sort not in {"stars","forks","help-wanted-issues","updated"}:raise GitHubValidationError("Unsupported sort.")
  p.update(sort=sort,order="desc")
 d=await get("/search/repositories",p)
 return {"source":"GitHub","query":q,"total_count":d.get("total_count"),"results":[{k:r.get(k) for k in ("full_name","description","html_url","default_branch","language","stargazers_count","forks_count","updated_at","license")} for r in d.get("items",[])]}
async def get_file(owner,repo,path,ref=None):
 if not owner or not repo or not path:raise GitHubValidationError("owner, repo and path are required.")
 d=await get(f"/repos/{owner}/{repo}/contents/{path}",{"ref":ref} if ref else None)
 if isinstance(d,list):return {"source":"GitHub","type":"directory","entries":[{k:x.get(k) for k in ("name","path","type","size","html_url")} for x in d]}
 content=None
 if d.get("content"):
  try:content=base64.b64decode(d["content"].replace("\n","")).decode()
  except (ValueError,UnicodeDecodeError):pass
 return {"source":"GitHub","type":"file","repository":f"{owner}/{repo}","path":d.get("path"),"html_url":d.get("html_url"),"download_url":d.get("download_url"),"sha":d.get("sha"),"content":content}
