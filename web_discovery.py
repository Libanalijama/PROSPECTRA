"""Public company discovery through Firecrawl's web search."""
from http.client import HTTPException, HTTPSConnection
import json
import os
import re
import subprocess
from urllib.parse import urlsplit

from contact_data import safe_url
from firecrawl_reader import MAX_RESPONSE_BYTES, ReaderError, executable, run_json

# These pages can supply search results but cannot establish an official company identity.
NON_COMPANY = {
    "linkedin.com", "facebook.com", "instagram.com", "youtube.com", "reddit.com", "x.com", "twitter.com",
    "clutch.co", "sortlist.com", "designrush.com", "goodfirms.co", "themanifest.com", "semrush.com",
    "google.com", "bing.com", "yell.com", "yelp.com", "trustpilot.com", "medium.com", "wikipedia.org",
    "glassdoor.com", "indeed.com", "creativepool.com", "companieshouse.gov.uk", "company-information.service.gov.uk",
    "agencyspotter.com", "upcity.com", "hubspot.com", "mailchimp.com", "gohighlevel.com", "highlevel.com",
    "fiverr.com", "upwork.com", "firecrawl.dev",
}
LISTING_TITLE = re.compile(r"\b(?:best|top|list of|directory of|companies reviewed|agencies reviewed)\b", re.I)
EDITORIAL_PATH = re.compile(
    r"/(?:blogs?|news|resources|insights|guides?|articles)(?:/|$)|/(?:how-to|(?:how|where|why|what)-to|start-a|"
    r"the-ultimate-guide|a-guide-to)-", re.I)
EDITORIAL_TITLE = re.compile(r"\b(?:how to|a guide to|the ultimate guide|start a)\b|\bblog\s*$", re.I)


class DiscoveryError(ValueError):
    pass


def public_words(value):
    return " ".join(re.findall(r"[\w-]+", value, flags=re.UNICODE)[:12])


def editorial_page(url):
    page = urlsplit(url)
    first_label = (page.hostname or "").removeprefix("www.").split(".")[0]
    return first_label in {"blog", "blogs", "news", "insights", "resources"} or bool(EDITORIAL_PATH.search(page.path))


def company_title(title, host):
    """A search title is a hint. The official page can supply a better name."""
    parts = [p.strip() for p in re.split(r"\s+[|–—-]\s+", title) if p.strip()]
    brand = host.removeprefix("www.").split(".")[0].replace("-", "")
    match = next((p for p in parts if brand in re.sub(r"[^a-z0-9]", "", p.casefold()) and len(p) < 70), "")
    return match or host.removeprefix("www.")


def cloud_search(query, limit, api_key=""):
    connection = HTTPSConnection("api.firecrawl.dev",timeout=25)
    try:
        body = json.dumps({"query":query,"limit":limit}).encode()
        headers={"Content-Type":"application/json","User-Agent":"PROSPECTRA/1.4"}
        if api_key:
            headers["Authorization"]="Bearer "+api_key
        connection.request("POST","/v2/search",body,headers)
        response = connection.getresponse()
        if response.status in {401,403} and api_key:
            raise DiscoveryError("Firecrawl rejected the API key.")
        if response.status in {402,429} and api_key:
            raise DiscoveryError("Firecrawl reached the account's search or credit limit.")
        if response.status in {401,402,403,429}:
            raise DiscoveryError("Firecrawl keyless search reached its limit. Add a Firecrawl API key in Search options.")
        if response.status!=200:
            raise DiscoveryError("Firecrawl web search is temporarily unavailable.")
        data = response.read(MAX_RESPONSE_BYTES+1)
        if len(data)>MAX_RESPONSE_BYTES:
            raise ReaderError("response exceeded the size limit")
        return json.loads(data)
    finally:
        connection.close()


def cli_search(binary, query, limit):
    env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG", "SSL_CERT_FILE") if k in os.environ}
    env.update(FIRECRAWL_CLOUD="search", FIRECRAWL_API_URL="https://api.firecrawl.dev",
               FIRECRAWL_CLI_CREDENTIALS=os.devnull)
    code, result = run_json([str(binary), "search", "--limit", str(limit), "--", query], env, 25)
    return {} if code else result


def search_companies(query, limit, api_key=""):
    binary = executable()
    size = min(limit,100)
    try:
        result = cli_search(binary,query,size) if binary and not api_key and size<=20 else cloud_search(query,size,api_key)
        if result.get("success") is not True:
            raise DiscoveryError("Firecrawl web search is unavailable.")
        hits = result["data"]["web"]
        if not isinstance(hits, list):
            raise ValueError
    except (TimeoutError,subprocess.TimeoutExpired):
        raise DiscoveryError("Firecrawl web search timed out.") from None
    except DiscoveryError:
        raise
    except (ReaderError, OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        raise DiscoveryError("Firecrawl web search returned an unreadable response.") from None

    return company_hits(hits[:size], "Firecrawl web search")


def company_hits(hits, source):
    """Turn search results into website candidates with no assumed fit or contacts."""
    items = []
    for hit in hits:
        if not isinstance(hit, dict) or not isinstance(hit.get("url"), str):
            continue
        url = safe_url(hit["url"])
        if not url:
            continue
        parsed = urlsplit(url)
        host = parsed.hostname
        title = str(hit.get("title") or "")[:240]
        # Company lists, app vendors and social profiles are not official business sites.
        if (any(host == skip or host.endswith("." + skip) for skip in NON_COMPANY)
                or LISTING_TITLE.search(title) or EDITORIAL_TITLE.search(title) or editorial_page(url)
                or re.search(r"\.[a-z0-9]{2,6}$", parsed.path, re.I)):
            continue
        items.append({
            "company": company_title(title, host), "website": f"{parsed.scheme}://{host}/",
            "location": "", "sector": "", "registry_number": "", "source": source,
            "source_url": url, "search_hint": title,
        })
    return items
