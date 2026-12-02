"""A small index of publicly documented UK company websites for a first search.

These entries contain no contact details or identities. Roles are company-level
functions described by the linked website. A site scan supplies current evidence.
"""
import json
import re
from urllib.parse import urlsplit


ANIMATION_DIRECTORY = "https://animstudios.org/"
ANIMATION_DATA = ANIMATION_DIRECTORY + "data/studios.json"
ANIMATION_ATTRIBUTION = "AnimStudios.org · CC BY 4.0 · company metadata selected"

GUIDE = (
    ("Digital FRK", "https://digitalfrk.com/", "https://digitalfrk.com/",
     "Digital marketing agency · CRM and automation", "London, UK", ""),
    ("Digital Media Team", "https://www.digitalmediateam.co.uk/", "https://www.digitalmediateam.co.uk/services/email-crm",
     "Digital marketing agency · Email and CRM", "Manchester, UK", ""),
    ("UK Marketing Service", "https://ukmarketingservice.com/", "https://ukmarketingservice.com/marketing-automation/",
     "Marketing automation agency · CRM and email", "United Kingdom", ""),
    ("AAZZ Agency", "https://aazzagency.co.uk/", "https://aazzagency.co.uk/services/digital-marketing-services/marketing-automation",
     "Digital marketing agency · Marketing automation", "United Kingdom", ""),

    ("A Productions", "https://aproductions.co.uk/", "https://aproductions.co.uk/about/",
     "Film & TV · Animation", "Bristol, UK", "Producer, Director, Studio Manager, Designer, Animator"),
    ("WONKY Films", "https://wonkyfilms.com/", "https://wonkyfilms.com/about/",
     "Animation · Production", "Bristol, UK", "Writer, Illustrator, Animator"),
    ("Aspect", "https://www.aspectfilmandvideo.co.uk/", "https://www.aspectfilmandvideo.co.uk/about",
     "Advertising · Video production agency", "Bristol, UK", "Director, Videographer, Editor, Animator, Illustrator, Designer, Photographer"),
)


def matches(field, needle):
    return all(word in field.casefold() for word in re.findall(r"\w+", str(needle or "").casefold()))


def search_catalog(payload):
    """Match all supplied terms locally. Never transmit user search terms."""
    items = []
    for company, website, url, sector, location, functions in GUIDE:
        fields = {
            "query": " ".join([company, sector, location, functions, website]),
            "sector": sector, "location": location, "role": functions,
        }
        if all(matches(field, payload.get(key)) for key, field in fields.items()):
            items.append(dict(company=company, website=website, source_url=url, sector=sector,
                              location=location, registry_number="", source="Public website guide",
                              status="Company starting point · confirm on the source", role_functions=functions))
    return {"items": items, "source": "UK public website guide"}


def animation_directory(payload, collector, validate_site, limit=40):
    """Read the openly licensed directory and retain company metadata only."""
    final, raw = collector.json_document(ANIMATION_DATA, {"animstudios.org"})
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("studios"), list):
        raise ValueError("The animation directory returned an unexpected format.")
    items = []
    seen = set()
    for studio in data["studios"]:
        if not isinstance(studio, dict):
            continue
        name = studio.get("name")
        candidate = studio.get("website")
        if not isinstance(name, str) or not name.strip() or not isinstance(candidate, str) or not candidate.strip():
            continue
        try:
            site = validate_site(candidate.strip())
        except ValueError:
            continue
        host = (urlsplit(site).hostname or "").removeprefix("www.")
        location = ", ".join(studio[k] for k in ("city", "country") if isinstance(studio.get(k), str) and studio[k].strip())
        sector = "Animation"
        searchable = f"{name} {location} {sector} {studio.get('animation_types', '')}"
        if host in seen or not matches(searchable, payload.get("query")) or not matches(location, payload.get("location")):
            continue
        seen.add(host)
        items.append({"company": name.strip(), "website": site, "location": location, "sector": sector,
                      "registry_number": "", "source": ANIMATION_ATTRIBUTION, "source_url": ANIMATION_DIRECTORY,
                      "status": "Directory listing. Confirm the official website."})
        if len(items) >= limit:
            break
    return {"items": items, "source": ANIMATION_ATTRIBUTION, "pages": [{"url": final, "status": "Read licensed directory data"}]}
