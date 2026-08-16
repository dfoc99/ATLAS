from __future__ import annotations
import os
from datetime import datetime
from xml.etree import ElementTree as ET
import httpx
URL="https://export.arxiv.org/api/query"; ATOM="http://www.w3.org/2005/Atom"

class ArxivError(Exception): pass
class ArxivValidationError(ArxivError): pass
class ArxivUpstreamError(ArxivError): pass


def _text(e):
    if e is None:
        return None
    v=" ".join("".join(e.itertext()).split())
    return v or None


def _date(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z","+00:00")).isoformat()
    except ValueError:
        return v
    

def _parse(e):
    eid=_text(e.find(f"{{{ATOM}}}id"))
    abstract_url=eid
    pdf=None
    
    for link in e.findall(f"{{{ATOM}}}link"):
        href=link.attrib.get("href")
        if link.attrib.get("rel")=="alternate":
            abstract_url=href
        if link.attrib.get("title")=="pdf" or link.attrib.get("type")=="application/pdf":
            pdf=href
            
    return {
        "arxiv_id":eid.rstrip("/").rsplit("/",1)[-1] if eid else None,
        "title":_text(e.find(f"{{{ATOM}}}title")),
        "abstract":_text(e.find(f"{{{ATOM}}}summary")),
        "authors":[x for x in [_text(a.find(f"{{{ATOM}}}name")) for a in e.findall(f"{{{ATOM}}}author")] if x],
        "published":_date(_text(e.find(f"{{{ATOM}}}published"))),
        "updated":_date(_text(e.find(f"{{{ATOM}}}updated"))),
        "arxiv_url":abstract_url,
        "pdf_url":pdf,
        "categories":[x for x in (c.attrib.get("term") for c in e.findall(f"{{{ATOM}}}category")) if x]
        }
    
    
async def search(
    query:str,
    max_results:int=10,
    start:int=0
    ):
    maximum=int(os.getenv("ARXIV_MAX_RESULTS","50"))
    if not isinstance(query,str) or not query.strip():
        raise ArxivValidationError("query must be non-empty.")
    if not isinstance(max_results,int) or isinstance(max_results,bool) or not 1<=max_results<=maximum:
        raise ArxivValidationError(f"max_results must be between 1 and {maximum}.")
    if not isinstance(start,int) or isinstance(start,bool) or start<0:
        raise ArxivValidationError("start must be >= 0.")
    
    try:
        async with httpx.AsyncClient(
                timeout=float(os.getenv("ARXIV_TIMEOUT_SECONDS","20")),
                headers={"User-Agent":os.getenv("ARXIV_USER_AGENT","technical-content-mcp/0.3.0")}
            ) as c:
            r=await c.get(URL,params={"search_query":query.strip(),"start":start,"max_results":max_results});r.raise_for_status();root=ET.fromstring(r.content)
    except ET.ParseError as e:
        raise ArxivUpstreamError("arXiv returned malformed XML.") from e
    except httpx.TimeoutException as e:
        raise ArxivUpstreamError("Timed out contacting arXiv.") from e
    except httpx.HTTPStatusError as e:
        raise ArxivUpstreamError(f"arXiv returned HTTP {e.response.status_code}.") from e
    except httpx.RequestError as e:
        raise ArxivUpstreamError("Could not connect to arXiv.") from e
    
    return {
        "source":"arXiv",
        "query":query.strip(),
        "results":[_parse(e) for e in root.findall(f"{{{ATOM}}}entry")]
        }
