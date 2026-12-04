"""PROSPECTRA local launcher and public-source research endpoints."""
import base64
from datetime import date
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

from analyse_pilot import EMAIL, GENERIC, IGNORED_LINE, PERSONAL, SOURCE_PATH_EXCLUSION, collect, fold, lines_for, reg, same_mailbox_owner
from contact_data import employer_mismatch, person_source
from fetch_public_pages import Collector, canonical, failure_message, collect as fetch
from source_guide import ANIMATION_DIRECTORY, animation_directory, search_catalog
from firecrawl_reader import FirecrawlReader, executable
from research_agent import research
from people_finder import company_numbers
import demo_sources
import http.client

class RegistryNoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# Registry credentials are sent only to the configured Companies House endpoint.
urlopen = build_opener(RegistryNoRedirect()).open

WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/":"index.html","/index.html":"index.html","/style.css":"style.css","/app.js":"app.js","/starter.js":"starter.js"}
ENDPOINT = "https://api.company-information.service.gov.uk/advanced-search/companies"
SIC = {
    "Film & TV":"59111,59112,59113,59120,59131,59133,60200",
    "Podcast & audio":"59200,60100",
    "Advertising":"73110,73120",
    "Software":"62011,62012,62020",
    "Talent & management":"78101",
}
ROLE = re.compile(r"\b(?:founder|[Cc]o-founder|chief|ceo|director|producer|executive|manager|officer|agent|partner|head of|coordinator|lead|president|editor|showrunner|publicist|advisor|consultant)\b",re.I)
TEAM_HEADING = re.compile(r"(?:(?:meet (?:our|the) |our )?(?:(?:leadership|management|executive) )?(?:team|leaders|founders|people)|team members)", re.I)
EXTERNAL_HEADING = re.compile(r"\b(?:clients?|customers?|testimonials?|case (?:studies|histor(?:y|ies))|reviews?|"
                              r"credits|collaborators|partners|what they say|success stories)\b", re.I)
NAME = re.compile(r"[^\W\d_][\w’'\-]+(?:\s+[^\W\d_][\w’'\-]+){1,4}",re.U)
NONPERSON = {"our","meet","about","contact","the","team","management","production","company","group","studios","limited","sales","general","department","film","work","careers","press","news"}
DIRECTORY_SKIP = {
    "linkedin.com","facebook.com","youtube.com","youtu.be","instagram.com","tiktok.com","twitter.com","x.com","google.com","google.co.uk","maps.apple.com",
    "vimeo.com","wordpress.com","wix.com","mailchimp.com","sharethis.com","apple.com","bit.ly","squarespace.com","github.com","eventbrite.com",
}

class ServiceError(Exception):
    def __init__(self,message,status=400):
        super().__init__(message)
        self.status=status

def website(value):
    value=str(value or "").strip()
    if "://" not in value:value="https://"+value
    try:
        url=urlsplit(value)
        h=(url.hostname or "").rstrip(".").lower()
        if len(value)>2048 or any(c.isspace() or ord(c)<32 for c in value) or "\\" in value:
            raise ValueError
        if url.scheme not in {"https","http"} or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}",h) or url.username or url.password:
            raise ValueError
        if url.port not in {None,80,443}:raise ValueError
    except ValueError:
        raise ServiceError("Enter a public company website, for example https://example.co.uk.") from None
    return canonical(value)

def contact_evidence(rows):
    grouped = {}
    for row in rows:
        key = row["channel_type"], row["value"].casefold(), row["source_url"]
        grouped.setdefault(key, {}).setdefault(row.get("office", "").casefold(), row)
    results = []
    for by_office in grouped.values():
        observations = [row for office, row in by_office.items() if office] or [by_office[""]]
        for row in observations:
            evidence = {
                "type": row["channel_type"], "value": row["value"], "url": row["source_url"],
                "date": date.today().isoformat(), "status": "Published candidate",
                "source_type": "Synthetic company website" if demo_sources.is_fixture(row["source_url"]) else row["source_kind"],
                "scope": row["source_scope"], "excerpt": row.get("excerpt", ""),
                "format": "Recognised syntax", "ownership": "Published association; review required",
                "deliverability": "Untested", "permitted_use": "Unassessed",
            }
            if row.get("office"):
                evidence["office"] = row["office"]
                evidence["source_lines"] = row["source_lines"]
            results.append(evidence)
    return results

def possible_name(text):
    text=text.strip("# *|–—·")
    if not NAME.fullmatch(text) or ROLE.search(text):return ""
    chunks=fold(text).split()
    if NONPERSON.intersection(chunks) or not all(x[0].isupper() for x in text.split() if x.lower() not in {"de","van","von","da","di"}):return ""
    return text

def people_sections(page, rows):
    tags = page.get("contact_context",{})
    path = urlsplit(page["url"]).path.casefold()
    roster = 1 if re.search(r"/(?:team|our-team|staff|our-people|people|leadership|management|founders?)(?:/|$)", path) else 0
    seen_heading = False
    external = 0
    trusted = set()
    blocked = set()
    for number,line in rows:
        tag = tags.get(number,"")
        level = int(tag[1]) if tag.startswith("h") else 0
        if level and external and level <= external:
            external = 0
        if level and roster and level <= roster and seen_heading:
            roster = 0
        # Some sites put client section titles in styled paragraphs.
        if ((level and EXTERNAL_HEADING.search(line)) or
                re.fullmatch(r"(?:what (?:our )?(?:clients|customers) (?:say|are saying)|testimonials?|our clients)[?.!]?",line,re.I)):
            external = level or 2
            roster = 0
        if level and TEAM_HEADING.fullmatch(line) and not external:
            roster = level
        seen_heading |= bool(level)
        if external:
            blocked.add(number)
        elif roster:
            trusted.add(number)
    return trusted, blocked


def find_people(page,domains,company=""):
    """Find tightly scoped name + role + published corporate email evidence."""
    if SOURCE_PATH_EXCLUSION.search(page["url"]) or not person_source(page["url"]):return {}
    src=reg(urlsplit(page["url"]).hostname or "")
    if src not in domains:return {}
    rows=lines_for(page)
    trusted, blocked = people_sections(page, rows)
    found={}
    for ix,(number,line) in enumerate(rows):
        if number in blocked or IGNORED_LINE.search(line):continue
        for m in EMAIL.finditer(line):
            email=m[0].lower()
            local,domain=email.split("@",1)
            if reg(domain) not in domains or reg(domain) in PERSONAL or GENERIC.fullmatch(local):continue
            before=line[:m.start()].strip(" ,:;·-–—|(").strip()
            prev=[s for n,s in rows[max(0,ix-3):ix] if n not in blocked]
            candidate=None
            # Same card. Stop on the first adjacent matching person.
            fragments=prev+([before] if before else [])
            for j in range(len(fragments)-1,-1,-1):
                text=fragments[j]
                segments=re.split(r"[,|]|\s+[-–—·]\s+",text,maxsplit=1)
                name=possible_name(segments[0])
                if name and same_mailbox_owner(email,name):
                    title=segments[1].strip() if len(segments)>1 else ""
                    if not ROLE.search(title):
                        around=fragments[max(0,j-1):j]+fragments[j+1:j+2]
                        title=next((v.strip("# *") for v in around if ROLE.search(v) and len(v)<90 and "@" not in v),"")
                    if title:candidate=(name,title)
                    break
                role_match=ROLE.search(text)
                if role_match and role_match.start()>3:
                    name=possible_name(text[:role_match.start()].strip(" ,:·–—-"))
                    if name and same_mailbox_owner(email,name):
                        candidate=(name,text[role_match.start():].strip(" ()"))
                        break
            if candidate:
                name,title=candidate
                if not employer_mismatch(title,company or src,page["url"]):
                    found[fold(name)]=(name,title)
    # A labelled team roster may publish names and roles without personal routes.
    # Leave testimonial authors, credits, and arbitrary name-like headings out.
    for i, (number, line) in enumerate(rows):
        if number in trusted:
            parts = re.split(r"\s+[|·–—-]\s+|,\s+", line, maxsplit=1)
            name = possible_name(parts[0])
            title = parts[1] if len(parts)==2 else rows[i+1][1] if i+1<len(rows) and rows[i+1][0] in trusted else ""
            if not name and (marker := ROLE.search(line)):
                name = possible_name(line[:marker.start()].strip())
                title = line[marker.start():]
            if (name and ROLE.search(title) and len(title) <= 72 and len(title.split()) <= 9
                    and not re.search(r"[@:.!?]", title)
                    and not re.search(r"\b(?:former|previous|past|client|guest|freelance|represent(?:ed|s))\b", title, re.I)
                    and not employer_mismatch(title,company or src,page["url"])):
                found.setdefault(fold(name), (name, title))
    return found


def scan_site(payload, progress=None, include_observations=False):
    site = website(payload.get("site"))
    company = str(payload.get("company") or urlsplit(site).hostname)[:160]
    known = str(payload.get("name") or "").strip()[:150]
    domain = reg(urlsplit(site).hostname)
    initial = payload.get("initial_page")
    if initial:
        initial = website(initial)
        if (urlsplit(initial).hostname.removeprefix("www.") == urlsplit(site).hostname.removeprefix("www.")):
            site = initial
    org = {"company_id":"scan", "organisation":company, "site":site, "domains":[domain]}
    pages = []
    options = {}
    if payload.get("reader") == "firecrawl":
        binary = executable()
        if not binary:
            raise ServiceError("Install Firecrawl Local or use the built-in reader.", 422)
        options["reader"] = FirecrawlReader(binary)
    for page in fetch([org], max_pages=5, **options):
        pages.append(page)
        if progress:
            progress({"url":page["url"], "status":page["status"]})
    readable = [p for p in pages if p["retrieved_lines"]]
    if payload.get("source") == "Firecrawl web search":
        company = next((p["site_name"] for p in readable if p.get("site_name")), company)
    people = {}
    claims = {}
    for page in readable:
        for key, (name, title) in find_people(page, {domain}, company).items():
            people.setdefault(key, (name, title))
            claims.setdefault(key, []).append({"role":title, "url":page["url"], "date":date.today().isoformat()})
    if known:
        people.setdefault(fold(known), (known, ""))
    people = dict(list(people.items())[:80])
    identities = [{"lead_id":key, "full_name":value[0]} for key, value in people.items()]
    evidence = []
    for page in readable:
        rows = lines_for(page)
        lines = dict(rows)
        _, blocked = people_sections(page, rows)
        evidence_rows = [r for r in collect(page, identities, org) if not r["lead_id"] or (
            person_source(page["url"]) and not any(int(n) in blocked for n in r["source_lines"].split("–")))]
        for row in evidence_rows:
            first, _, last = row["source_lines"].partition("–")
            # Show the actual publication surrounding the matched value.
            row["excerpt"] = " · ".join(lines[i] for i in range(int(first), int(last or first) + 1) if i in lines)[:420]
        for link, label in page.get("profiles", []):
            # The published link itself names the person; shared corporate profiles do not qualify.
            for key, (name, _) in people.items():
                if fold(label) in {fold(name), fold(name + " LinkedIn"), fold("LinkedIn " + name)}:
                    evidence_rows.append(dict(channel_type="Professional profile", value=link, lead_id=key,
                                              source_url=page["url"], source_kind="Official organisation website",
                                              source_scope="Named link on company page", excerpt=label))
        if page.get("reader"):
            for row in evidence_rows:
                row["source_kind"] += " · " + page["reader"]
        evidence.extend(evidence_rows)
    named = []
    for key, (name, title) in people.items():
        contacts = contact_evidence([r for r in evidence if r["lead_id"] == key])
        sources = claims.get(key, [])
        if contacts or sources:
            named.append({"name":name, "role":title, "role_source_url":sources[0]["url"] if sources else "",
                          "role_origin":"Company website" if sources else "", "role_claims":sources, "contacts":contacts})
    result = {"company":company, "company_contacts":contact_evidence([r for r in evidence if not r["lead_id"]]),
              "people":named, "pages":[{"url":p["url"], "status":p["status"]} for p in pages],
              "registry_numbers":company_numbers([line for page in readable for _, line in lines_for(page)])}
    if not result["company_contacts"] and not any(person["contacts"] for person in named):
        result["summary"] = ("No published contact evidence appeared in the pages read."
                             if readable else "No public pages could be read. Open the fetch attempts for details.")
    if include_observations:
        observations = []
        for page in readable:
            rows = lines_for(page)
            _, blocked = people_sections(page, rows)
            tags = page.get("contact_context",{})
            observations.extend({"url":page["url"], "text":line[:300], "address":tags.get(number)=="address"}
                                for number,line in rows[:400] if 8<=len(line)<=500 and number not in blocked)
        result["observations"] = observations
    return result

class Directory(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current=None
        self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            a=dict(attrs)
            self.current=(a.get("href") or "",[])
        elif tag=="img" and self.current:
            text=dict(attrs).get("alt")
            if text:self.current[1].append(text)
    def handle_data(self,data):
        if self.current:self.current[1].append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.current:
            href,pieces=self.current
            self.links.append((href," ".join(" ".join(pieces).split())))
            self.current=None

def directory_links(parser,source,limit=40):
    home=reg(urlsplit(source).hostname)
    selected={}
    for dest,label in parser.links:
        try:url=website(urljoin(source,dest))
        except ServiceError:continue
        host=reg(urlsplit(url).hostname)
        if host==home or host in DIRECTORY_SKIP or host in selected or re.search(r"\.(?:pdf|jpg|png|zip)$",url,re.I):continue
        label=label.strip(" —:|")
        if not (3<=len(label)<=90 and any(ch.isalpha() for ch in label)):continue
        if re.search(r"^(?:visit(?: website)?|website|learn more|read more|here|click here|privacy|follows? us|contact|directions|book now|register|sponsor|partner|view (?:more|details))\b",label,re.I):continue
        selected[host]={"company":label,"website":url,"location":"","sector":"","registry_number":"",
            "source":"Public directory","source_url":source,"status":"Review before importing"}
        if len(selected)>=limit:break
    return list(selected.values())

def discover_directory(payload):
    url=website(payload.get("url"))
    try:
        limit=int(payload.get("limit",40))
    except (ValueError,TypeError):
        raise ServiceError("Enter a directory limit between 1 and 300.") from None
    if not 1<=limit<=300:
        raise ServiceError("Enter a directory limit between 1 and 300.")
    domains={reg(urlsplit(url).hostname)}
    if url == ANIMATION_DIRECTORY:
        def validate_site(value):
            try:
                site = website(value)
            except ServiceError as exc:
                raise ValueError(str(exc)) from None
            if reg(urlsplit(site).hostname) in DIRECTORY_SKIP:
                raise ValueError("Use an official company website.")
            return site
        try:
            return animation_directory(payload, Collector(), validate_site, limit)
        except (OSError, ValueError, LookupError, http.client.HTTPException) as exc:
            raise ServiceError("Animation directory unavailable. " + failure_message(exc), 422) from None
    try:
        final_url, html = Collector().document(url,domains)
        parser = Directory()
        parser.feed(html)
    except (OSError, ValueError, LookupError, http.client.HTTPException) as exc:
        raise ServiceError("Directory unavailable. " + failure_message(exc), 422) from None
    results = directory_links(parser,final_url,limit)
    if demo_sources.is_fixture(url):
        for item in results:
            item.update(sector="Film & TV", location="Bristol, UK", source="Synthetic directory")
    return {"items":results, "source":"Synthetic directory" if demo_sources.is_fixture(url) else "Public directory"}

def search_registry(payload):
    company=str(payload.get("query") or "").strip()[:110]
    location=str(payload.get("location") or "").strip()[:80]
    sector=str(payload.get("sector") or "").strip()
    key=str(payload.get("key") or os.environ.get("PROSPECTRA_COMPANIES_HOUSE_KEY") or "").strip()
    if not key:raise ServiceError("Enter a Companies House REST API key to search the UK register.")
    if len(key)>150 or "\n" in key or "\r" in key:raise ServiceError("The Companies House key format is invalid.")
    if not (company or location or SIC.get(sector)):raise ServiceError("Enter a company keyword, a location or a sector.")
    args={"company_status":"active","size":25}
    if company:args["company_name_includes"]=company
    if location:args["location"]=location
    if sector in SIC:args["sic_codes"]=SIC[sector]
    encoded=base64.b64encode((key+":").encode()).decode("ascii")
    try:
        req=Request(ENDPOINT+"?"+urlencode(args),headers={"Authorization":"Basic "+encoded,"Accept":"application/json"})
        with urlopen(req,timeout=12) as response:
            data=json.loads(response.read(1_000_000))
    except HTTPError as e:
        if e.code==404:return {"items":[],"source":"Companies House"}
        if e.code in (401,403):raise ServiceError("Companies House rejected the API key. Check that it is a REST API key.",422) from None
        raise ServiceError(f"Companies House returned HTTP {e.code}.",502) from None
    except (OSError,ValueError,URLError):
        raise ServiceError("The Companies House API could not be reached.",502) from None
    items=[]
    for q in data.get("items",[]):
        number=str(q.get("company_number") or "")
        if not re.fullmatch(r"[A-Za-z0-9]{6,12}",number):continue
        addr=q.get("registered_office_address") or {}
        town=", ".join(str(addr[k]) for k in ("locality","region") if addr.get(k))
        name=q.get("company_name") or ""
        if name:items.append(dict(company=name,website="",location=town,sector=sector,registry_number=number,
            source="Companies House",source_url="https://find-and-update.company-information.service.gov.uk/company/"+number,
            status="Active registered company"))
    return {"items":items,"source":"Companies House"}

def research_leads(payload, progress):
    return research(payload, progress, discover_directory, search_catalog, scan_site, executable() is not None)


ACTIONS={"/api/catalog":search_catalog,"/api/scan":scan_site,"/api/directory":discover_directory,"/api/registry":search_registry,"/api/research":research_leads}

def dispatch(method, path, raw=b"", runtime=None, mode="local"):
    from local_service import dispatch as serve_request
    return serve_request(method, path, raw, ACTIONS, ServiceError, runtime, mode)


if __name__ == "__main__":
    from local_service import run
    run(dispatch)
