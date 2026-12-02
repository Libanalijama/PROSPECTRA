"""Turn a product brief into a bounded, source-backed prospecting run."""
from pathlib import Path
import json
import os
import re
import subprocess
from urllib.parse import urlsplit

from analyse_pilot import EMAIL, PHONE
from contact_data import clean, safe_url
from jobs import scan_rows
from source_guide import ANIMATION_DIRECTORY

MAX_COMPANIES = 4
MAX_PERSON_CANDIDATES = 4
MAX_TERMS = 4
COUNTRY_UK = ("united kingdom", "uk", "england", "scotland", "wales", "northern ireland")


def planner_executable():
    configured = os.environ.get("PROSPECTRA_PLANNER_BIN")
    binary = Path(configured) if configured else Path(__file__).resolve().parents[1] / "ResearchPlanner"
    return binary if binary.is_absolute() and binary.is_file() and os.access(binary, os.X_OK) else None


def generate_terms(brief):
    binary = planner_executable()
    if not binary:
        return {}
    try:
        result = subprocess.run([binary], input=json.dumps(brief).encode(), capture_output=True, timeout=16, check=True)
        data = json.loads(result.stdout)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def terms(explicit, suggested):
    if not isinstance(suggested, list):
        suggested = []
    values = [*re.split(r"[,;\n]", explicit), *suggested[:MAX_TERMS]]
    return list(dict.fromkeys(value.strip().casefold() for value in values if isinstance(value, str)
                              and 2 <= len(value.strip()) <= 75 and not re.search(r"https?://|[@<>]", value)))[:MAX_TERMS]


def plan_for(payload):
    brief = {name: clean(payload.get(name), 1000 if name == "product" else 180)
             for name in ("product", "industry", "location", "role", "signals")}
    if not brief["product"]:
        raise ValueError("Describe the product or service you sell.")
    suggestions = generate_terms(brief)
    industry = terms(brief["industry"], suggestions.get("industries"))
    if not industry and "animation" in brief["product"].casefold():
        industry = ["animation"]
    location = terms(brief["location"], [])
    if any(location) and location[0] in COUNTRY_UK[:2]:
        location = list(COUNTRY_UK)
    if not industry and not any(brief[k] for k in ("location", "role", "signals")) and not suggestions:
        raise ValueError("Add a target industry, location, buyer role or buying signal for manual research.")
    return {
        "industry": industry, "location": location,
        "role": terms(brief["role"], suggestions.get("roles")),
        "signal": terms(brief["signals"], suggestions.get("signals")),
        "mode": "Apple on-device AI" if suggestions else "Manual criteria",
    }


def match(text, candidates, require_affirmative=False):
    field = " ".join(re.findall(r"\w+", text.casefold()))
    for candidate in candidates:
        words = re.findall(r"\w+", candidate.casefold())
        if not words:
            continue
        for hit in re.finditer(r"\b" + r"s?\s+".join(re.escape(w) for w in words) + r"s?\b", field):
            lead_in = field[:hit.start()].split()[-4:]
            if not require_affirmative or not {"not", "no", "never", "without"}.intersection(lead_in):
                return candidate
    return ""


def observed_text(value):
    out = PHONE.sub("[phone]", EMAIL.sub("[email]", value))
    return " ".join(out.split())[:240]


def candidate_score(item, plan):
    return (3 * bool(match(item["sector"] + " " + item["company"], plan["industry"]))
            + 2 * bool(match(item["location"], plan["location"]))
            + bool(match(item.get("role_functions", ""), plan["role"])))


def fit_for(item, result, plan, person=None):
    directory = {"url": item["source_url"], "text": " · ".join(filter(None, [item["sector"], item["location"]]))}
    observations = result.get("observations", [])
    industry_basis = [directory, *observations]
    location_basis = [directory, *observations]
    role_basis = []
    if person:
        role_basis = [{"text": c["role"], "url": c["url"]} for c in person.get("role_claims", [])]
    else:
        role_basis = [{"text": c["role"], "url": c["url"]} for p in result["people"] for c in p.get("role_claims", [])]
    criteria = [
        ("industry", "Industry", industry_basis, 3),
        ("location", "Location", location_basis, 2),
        ("role", "Buyer role", role_basis, 3),
        ("signal", "Buying signal", observations, 2),
    ]
    matches = []
    score = 0
    possible = 0
    for key, label, sources, weight in criteria:
        if not plan[key]:
            continue
        possible += weight
        for source in sources:
            query = match(source["text"], plan[key], require_affirmative=(key == "signal")) if source["url"] else ""
            if query:
                matches.append({"criterion": label, "term": query, "text": observed_text(source["text"]), "url": source["url"]})
                score += weight
                break
    return {"score": score, "possible": possible, "matches": matches, "mode": plan["mode"]}


def candidate_sites(items):
    seen = set()
    for item in items:
        url = safe_url(item.get("website"), add_scheme=True)
        if not url:
            continue
        host = urlsplit(url).hostname.removeprefix("www.")
        if host not in seen:
            seen.add(host)
            yield dict(item, website=url)


def research(payload, progress, discover, guide, scan, firecrawl_available):
    plan = plan_for(payload)
    progress({"status": f'Prepared criteria using {plan["mode"]}'})
    directory = clean(payload.get("url"), 2000)
    items = guide({})["items"]
    if directory or match("Animation studio", plan["industry"]):
        try:
            location = clean(payload.get("location"), 100)
            if location.casefold() == "uk":
                location = "United Kingdom"
            source = discover({"url": directory or ANIMATION_DIRECTORY, "location": location})
            items = source["items"] if directory else items + source["items"]
            progress({"url": directory or ANIMATION_DIRECTORY, "status": f'Found {len(source["items"])} directory candidates'})
        except (ValueError, OSError) as exc:
            progress({"status": str(exc)[:180] or "Directory unavailable"})
        except Exception as exc:
            if not hasattr(exc, "status"):
                raise
            progress({"status": str(exc)[:180] or "Directory unavailable"})
    ordered = sorted(candidate_sites(items), key=lambda item: candidate_score(item, plan), reverse=True)[:MAX_COMPANIES]
    rows = []
    for item in ordered:
        website = item["website"]
        progress({"url": website, "status": "Checking company fit and published contacts"})
        request = dict(item, site=website, reader="firecrawl" if firecrawl_available else "builtin")
        result = scan(request, progress=progress, include_observations=True)
        collected = scan_rows(request, result)
        company = next((row for row in collected if not row.get("name")), dict(item, contacts=[]))
        company.update(source="Lead research · " + item["source"], source_url=item["source_url"],
                       research_fit=fit_for(item, result, plan))
        if not company["research_fit"]["score"] and any(plan[k] for k in ("industry", "location", "role", "signal")):
            continue
        rows.append(company)
        people = {p["name"]: p for p in result["people"]}
        named = [r for r in collected if r.get("name")]
        for row in named:
            row["research_fit"] = fit_for(item, result, plan, people[row["name"]])
        if plan["role"]:
            named = [r for r in named if any(m["criterion"] == "Buyer role" for m in r["research_fit"]["matches"])]
        rows.extend(sorted(named, key=lambda r: r["research_fit"]["score"], reverse=True)[:MAX_PERSON_CANDIDATES])
    rows.sort(key=lambda r: r["research_fit"]["score"], reverse=True)
    return {"items": rows, "use_progress_pages": True}
