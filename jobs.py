"""Bounded on-device research jobs. Only accepted evidence becomes a lead."""
from copy import deepcopy
from datetime import date
from urllib.parse import urlsplit
from threading import Lock, Thread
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
                         observed=date.today().isoformat(), source_url=source, role_claims=person.get("role_claims", []), contacts=person["contacts"]))
    return rows


def project_title(kind, payload):
    fields = {"research": ("product", "location"), "scan": ("company",), "catalog": ("query", "sector"),
              "directory": ("query", "location"), "registry": ("query", "location")}
    explicit = payload.get("title")
    if isinstance(explicit, str) and explicit.strip():
        return explicit
    parts = [" ".join(str(payload.get(key) or "").split()) for key in fields.get(kind, ())]
    if kind == "research" and parts[0]:
        parts[0] = parts[0].split(". ", 1)[0]
        if len(parts[0]) > 65:
            parts[0] = parts[0][:65].rsplit(" ", 1)[0] + "…"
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
            job = {"id": job_id, "kind": kind, "status": "queued", "pages": [], "count": 0}
            self.items[(workspace, job_id)] = job

        def progress(page):
            with self.lock:
                if "plan" in page:
                    job["plan"] = page["plan"]
                if "stats" in page:
                    job["stats"] = page["stats"]
                if page.get("status"):
                    job["pages"].append({"url": page.get("url", ""), "status": page["status"]})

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
                pages = self.get(workspace, job_id)["pages"] if result.get("use_progress_pages") else result.get("pages", [])
                staged = store.call("stage", {"rows": rows, "run": {"id": job_id, "kind": kind,
                                                                "title": project_title(kind, payload),
                                                                "summary": result.get("summary", "")}})
                count = staged["count"]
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
                               stats=result.get("stats"))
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
