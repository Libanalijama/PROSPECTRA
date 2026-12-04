"""Bounded on-device research jobs. Only accepted evidence becomes a lead."""
from copy import deepcopy
from datetime import date
import re
from threading import Lock, Thread
from urllib.parse import urlsplit
from uuid import uuid4


class BusyError(ValueError):
    pass


def scan_rows(payload, result):
    site = payload["site"]
    org = {"company": result["company"], "website": site, "source_url": site,
           "source": "Company website", "registry_number": payload.get("registry_number", ""),
           "sector": payload.get("sector", ""), "location": payload.get("location", "")}
    rows = []
    if result["company_contacts"]:
        rows.append(dict(org, contacts=result["company_contacts"]))
    for person in result["people"]:
        source = person.get("role_source_url") or next((c["url"] for c in person["contacts"] if c.get("url")), site)
        rows.append(dict(org, name=person["name"], role=person["role"], role_source_url=person.get("role_source_url",""),
                         role_origin=person.get("role_origin",""), observed=date.today().isoformat(), source_url=source,
                         **({"source": person["role_origin"]} if person.get("role_origin") in {"Companies House", "Web search"} else {}),
                         role_claims=person.get("role_claims", []), contacts=person["contacts"]))
    return rows


def title_phrase(value, limit):
    acronyms = {"ai": "AI", "b2b": "B2B", "b2c": "B2C", "crm": "CRM", "it": "IT", "saas": "SaaS",
                "seo": "SEO", "uk": "UK", "us": "US", "usa": "US"}
    words = re.findall(r"[\w]+(?:[-’'][\w]+)*", value.casefold())
    return " ".join(acronyms.get(word, word.capitalize()) for word in words[:limit] if len(word) <= 22)


def research_project_title(plan):
    subject = next((plan[key][0] for key in ("industry", "role", "signal", "workflow") if plan.get(key)), "Lead research")
    subject = re.sub(r"\bagency$", "agencies", subject, flags=re.I)
    audience = title_phrase(subject, 5) or "Lead Research"
    place = next(iter(plan.get("location", [])), "")
    place = {"united kingdom": "UK", "united states": "US", "united states of america": "US"}.get(place.casefold(), place)
    headline = " ".join(filter(None, (title_phrase(place, 3), audience)))
    return " · ".join(filter(None, (headline, plan.get("title_focus"))))


def project_title(kind, payload, suggested_title=""):
    fields = {"scan": ("company",), "catalog": ("query", "sector"),
              "directory": ("query", "location"), "registry": ("query", "location")}
    explicit = payload.get("title")
    if isinstance(explicit, str) and explicit.strip():
        return explicit
    if kind == "research":
        return suggested_title or "Lead Research"
    parts = [" ".join(str(payload.get(key) or "").split()) for key in fields.get(kind, ())]
    url = str(payload.get("site") or payload.get("url") or "")
    if not any(parts) and url:
        parts.append(urlsplit(url if "://" in url else "https://" + url).hostname or "")
    return " · ".join(filter(None, parts))


class ResearchJobs:
    def __init__(self):
        self.lock = Lock()
        self.items = {}

    def get(self, workspace, job_id):
        with self.lock:
            job = self.items.get((workspace, job_id))
            if not job:
                raise KeyError(job_id)
            return deepcopy(job)

    def start(self, workspace, store, kind, payload, action):
        job_id = uuid4().hex
        with self.lock:
            running = [j for j in self.items.values() if j["status"] in ("queued", "running")]
            if len(running) >= 2:
                raise BusyError("Two research jobs are already running. Try again when one finishes.")
            if len(self.items) >= 128:
                oldest = next(k for k, v in self.items.items() if v["status"] in ("complete", "failed"))
                self.items.pop(oldest)
            job = {"id": job_id, "kind": kind, "status": "queued", "pages": [], "count": 0, "checkpoints":0}
            if kind == "research":
                job["discovery"] = payload.get("discovery")
            self.items[(workspace, job_id)] = job

        def stage(rows, result, append=False):
            return store.call("stage", {"rows":rows,"run":{"id":job_id,"kind":kind,"append":append,
                              "title":project_title(kind,payload,result.get("project_title")),
                              "summary":result.get("summary","")}})

        def progress(page):
            if "checkpoint" in page:
                saved=stage(page["checkpoint"],page,append=True)
                with self.lock:
                    job["checkpoints"]+=1
                    job["count"]+=saved["count"]
                    job["pending_count"]=saved["pending_count"]
            with self.lock:
                if "plan" in page:
                    job["plan"] = page["plan"]
                if "stats" in page:
                    job["stats"] = page["stats"]
                if page.get("status"):
                    job["pages"].append({"url": page.get("url", ""), "status": page["status"]})
                    if len(job["pages"])>350:
                        del job["pages"][0]

        def run():
            with self.lock:
                job["status"] = "running"
            try:
                if kind == "scan":
                    result = action(payload, progress=progress)
                    rows = scan_rows(payload, result)
                elif kind == "research":
                    result = action(payload, progress)
                    rows = result["items"]
                else:
                    result = action(payload)
                    rows = result["items"]
                current = self.get(workspace, job_id)
                pages = current["pages"] if result.get("use_progress_pages") else result.get("pages", [])
                streamed = current["checkpoints"]>0
                staged = stage([] if streamed else rows,result,append=streamed)
                count = current["count"]+staged["count"]
                pending_count = staged["pending_count"]
                summary = f"{count} new review item{'s' if count != 1 else ''}."
                if pending_count and pending_count!=count:
                    summary = f"{pending_count} pending review items from this run. {count} new."
                elif rows and not count:
                    summary = "Findings already reviewed."
                elif not rows:
                    summary = result.get("summary") or "No matching findings. Inspect the source or try another search."
                if result.get("summary") and rows:
                    summary = f'{result["summary"]} {summary}'
                store.call("history", {"kind": kind, "summary": summary, "pages": pages[-350:]})
                with self.lock:
                    job.update(status="complete", count=count, pending_count=pending_count, pages=pages, summary=summary,
                               stats=result.get("stats"), search_warning=result.get("search_warning", ""))
            except Exception as exc:
                # Do not put credential-bearing request objects or private contacts in logs.
                error = str(exc) if isinstance(exc, ValueError) or hasattr(exc, "status") else "The local research job could not finish."
                try:
                    store.call("history", {"kind": kind, "summary": error, "pages": self.get(workspace, job_id)["pages"][-350:]})
                except Exception:
                    pass
                finally:
                    with self.lock:
                        job.update(status="failed", error=error)
        Thread(target=run, daemon=True, name="prospectra-research").start()
        return {"id": job_id, "status": "queued"}
