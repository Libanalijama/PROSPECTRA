"""Local SQLite workspace. All operations, including review and restore, are atomic."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from contact_data import (
    COMPANY_CHANNELS, META, as_dict, as_list, clean, csv_rows, digest, domain, export_csv, export_project_csv,
    key, misattributed_person, normalize, normalize_fit, norm_value, outreach_contacts, outreach_rows, restricted, safe_url,
)
from jobs import research_project_title

SCHEMA = """
CREATE TABLE companies (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, website TEXT NOT NULL, sector TEXT NOT NULL,
 location TEXT NOT NULL, registry_number TEXT NOT NULL);
CREATE TABLE people (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE leads (
 id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies, person_id TEXT REFERENCES people,
 role TEXT NOT NULL, saved INTEGER NOT NULL CHECK(saved IN (0,1)),
 held INTEGER NOT NULL CHECK(held IN (0,1)), source TEXT NOT NULL, source_url TEXT NOT NULL,
 source_ids TEXT NOT NULL, observed TEXT NOT NULL);
CREATE UNIQUE INDEX company_lead ON leads(company_id) WHERE person_id IS NULL;
CREATE UNIQUE INDEX person_at_company ON leads(person_id,company_id) WHERE person_id IS NOT NULL;
CREATE TABLE channels (
 id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies,
 lead_id TEXT REFERENCES leads, type TEXT NOT NULL, value TEXT NOT NULL, digest TEXT NOT NULL);
CREATE UNIQUE INDEX company_channel ON channels(company_id,type,digest) WHERE lead_id IS NULL;
CREATE UNIQUE INDEX lead_channel ON channels(lead_id,type,digest) WHERE lead_id IS NOT NULL;
CREATE TABLE evidence (channel_id TEXT NOT NULL REFERENCES channels ON DELETE CASCADE, data TEXT NOT NULL,
 PRIMARY KEY(channel_id,data));
CREATE TABLE claims (lead_id TEXT NOT NULL REFERENCES leads, data TEXT NOT NULL, PRIMARY KEY(lead_id,data));
CREATE TABLE review_queue (id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL, data TEXT NOT NULL,
 decision TEXT NOT NULL CHECK(decision IN ('pending','accepted','rejected')), lead_id TEXT REFERENCES leads);
CREATE TABLE suppression (digest TEXT PRIMARY KEY);
CREATE TABLE events (id TEXT PRIMARY KEY, time TEXT NOT NULL, kind TEXT NOT NULL, summary TEXT NOT NULL, pages TEXT NOT NULL);
"""
ADD_SOURCES = """CREATE TABLE record_sources (lead_id TEXT NOT NULL REFERENCES leads,
                    data TEXT NOT NULL, PRIMARY KEY(lead_id,data))"""
ADD_RUNS = """
CREATE TABLE review_runs (id TEXT PRIMARY KEY, kind TEXT NOT NULL, time TEXT NOT NULL, summary TEXT NOT NULL);
CREATE TABLE review_run_items (run_id TEXT NOT NULL REFERENCES review_runs, review_id TEXT NOT NULL REFERENCES review_queue,
 position INTEGER NOT NULL, PRIMARY KEY(run_id,review_id));
CREATE INDEX review_item_runs ON review_run_items(review_id);
"""
RUN_TABLES = {"review_runs", "review_run_items"}
TABLES = ("companies","people","leads","channels","evidence","claims","review_queue","suppression","events",
          "record_sources","review_runs","review_run_items")

def uid():
    return uuid4().hex

def pack(v):
    return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(",",":"))

def dic(rows):
    return [dict(r) for r in rows]

def contact_identity(c):
    return c["type"],norm_value(c["value"])

def fingerprint(row):
    # Date is material for an observation. A previously rejected unchanged
    # candidate is still recognized on another day (separate decision key).
    return hashlib.sha256(pack(row).encode()).hexdigest()

def decision_key(row):
    copy={k:v for k,v in row.items() if k not in ("observed","contacts","role_claims","saved")}
    copy["role_claims"]=[{k:v for k,v in c.items() if k!="date"} for c in row.get("role_claims", [])]
    copy["contacts"]=sorted(({k:v for k,v in c.items() if k!="date"} for c in row["contacts"]),key=pack)
    return fingerprint(copy)

def ensure_matching_input(rows):
    for r in rows:
        as_dict(r)
        if not clean(r.get("company")):
            raise ValueError("Each row needs a company. Remove empty company rows and try again.")

def explicit_suppressions(rows):
    marks=set()
    for r in rows:
        whole=any(restricted(r.get(k)) for k in ("suppression_status","suppressed"))
        for c in as_list(r.get("contacts",[]),500):
            as_dict(c)
            if whole or any(restricted(c.get(k)) for k in ("suppression_status","suppressed","restricted","contact_restriction","permitted_use","status")):
                if c.get("value"):
                    marks.add(digest(c["value"]))
        if whole and r.get("profile"):
            marks.add(digest(r["profile"]))
    return marks

class Matches:
    """Index stable identifiers, then suggest weaker name matches for manual review."""
    def __init__(self, rows):
        self.rows={}
        self.by_key={}
        for row in rows:
            self.add(row)

    @staticmethod
    def keys(r):
        org=key(r["company"])
        name=key(r["name"])
        ids=r.get("source_ids",{})
        orgs=set()
        for k,v in (("domain",domain(r["website"])),("registry",r["registry_number"]),("source-company",ids.get("company_id"))):
            if v: orgs.add((k,v.casefold()))
        strong=set()
        for k,v in (("source-row",ids.get("source_id")),("source-person",ids.get("person_id"))):
            if v: strong.add((k,v.casefold()))
        if name:
            for c in r["contacts"]:
                if c["type"]=="Professional profile" or (c["type"]=="Named work email" and c["ownership"]!="Unconfirmed"):
                    strong.add((c["type"],norm_value(c["value"])))
        return orgs,strong,org,name

    def add(self,row):
        self.rows[row["id"]]=row
        orgs,strong,org,name=self.keys(row)
        tags=strong|({("person-name",name)} if name else orgs|{("company-name",org)})
        for tag in tags:
            self.by_key.setdefault(tag,set()).add(row["id"])

    def resolve(self,r):
        orgs,strong,org,name=self.keys(r)
        def hits(keys):
            return set().union(*(self.by_key.get(k,()) for k in keys))
        stable=hits(strong)
        if name:
            weak=hits({("person-name",name)})
        else:
            stable|=hits(orgs)
            weak=hits({("company-name",org)})
        candidates=sorted(stable or weak)
        candidates=[i for i in candidates if bool(self.rows[i]["name"])==bool(name)]
        outcome="new"
        why="New record"
        if candidates:
            outcome="conflict"
            why="Similar name only. Check the identity before linking."
            if len(candidates)>1:
                why="Several records may match. Choose an assignment or keep a separate record."
            elif stable:
                other=self.rows[candidates[0]]
                old_orgs,_,old_org,old_name=self.keys(other)
                differing_org_keys=any(k==old_k and v!=old_v for k,v in orgs for old_k,old_v in old_orgs)
                changed_employer=(not orgs.intersection(old_orgs) and org!=old_org)
                changed_role=bool(r["role"] and other["role"] and key(r["role"])!=key(other["role"]))
                if differing_org_keys or changed_employer:
                    why="Company identifiers or employer assignments disagree. Review the dated claims."
                elif name and (old_name!=name or changed_role):
                    why="The name or role differs from a saved assignment. Both dated claims can be retained."
                else:
                    outcome,why="duplicate","A stable identifier matches a saved or staged record."
        matches=[{k:self.rows[i][k] for k in ("id","company","name","role")} for i in candidates]
        return {"match":outcome,"reason":why,"matches":matches}

class Workspace:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(self.path,os.O_CREAT|os.O_RDWR,0o600)
        os.close(fd)
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            version=db.execute("PRAGMA user_version").fetchone()[0]
            if version==0:
                for statement in SCHEMA.split(";"):
                    if statement.strip():db.execute(statement)
                version=1
            if version==1:
                db.execute(ADD_SOURCES)
                for row in db.execute("SELECT id,source,source_url,source_ids,observed FROM leads"):
                    self.record_source(db,row["id"],dict(row,source_ids=json.loads(row["source_ids"])))
                version=2
            if version==2:
                for statement in ADD_RUNS.split(";"):
                    if statement.strip():db.execute(statement)
                version=3
            if version==3:
                db.execute("ALTER TABLE review_runs ADD COLUMN title TEXT NOT NULL DEFAULT ''")
                version=4
            if version==4:
                self.summarize_legacy_titles(db)
                db.execute("PRAGMA user_version=5")
            elif version!=5:
                raise ValueError("This workspace requires a newer PROSPECTRA release.")
            db.commit()

    @staticmethod
    def summarize_legacy_titles(db):
        runs=db.execute("SELECT id,title FROM review_runs WHERE kind='research' AND instr(title,'…')>0").fetchall()
        for run in runs:
            brief, _, location = run["title"].partition(" · ")
            # Older releases clipped brief sentences at 65 characters. A short label may use ellipses intentionally.
            if not (45 <= len(brief) <= 66 and brief.endswith("…") and
                    re.search(r"^(?:I|We|An?)\b|\b(?:where|which|that|with|helps|allows)\b", brief, re.I)):
                continue
            counts = Counter()
            for entry in db.execute("""SELECT q.data FROM review_run_items i JOIN review_queue q ON q.id=i.review_id
                    WHERE i.run_id=? AND q.decision<>'rejected' ORDER BY i.position""", (run["id"],)):
                row = json.loads(entry["data"])
                if row.get("name"):
                    continue
                fit = row.get("research_fit") or {}
                sector = next((match["term"] for match in fit.get("matches", [])
                               if match["criterion"] == "Industry"), row.get("sector", ""))
                if sector:
                    counts[sector.casefold()] += 1
            industry = [sector for sector, _ in counts.most_common(1)]
            crm = bool(re.search(r"\bgo[-\s]?high(?:er)?[-\s]?level\b", brief, re.I))
            title = research_project_title({"industry": industry, "location": [location],
                                            "title_focus": "CRM & Funnels" if crm else ""})
            db.execute("UPDATE review_runs SET title=? WHERE id=?", (title,run["id"]))

    def connect(self):
        db=sqlite3.connect(self.path,timeout=15)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def call(self,action,payload=None):
        p=as_dict({} if payload is None else payload)
        with closing(self.connect()) as db:
            db.execute("BEGIN" if action in {"state","export","project","project-export","import-preview","backup"} else "BEGIN IMMEDIATE")
            try:
                result=self._call(db,action,p)
            except (sqlite3.IntegrityError,KeyError,TypeError,IndexError):
                raise ValueError("The request contains inconsistent workspace data.") from None
            db.commit()
            return result

    def _call(self,db,action,p):
        if action=="state":
            leads=self.leads(db)
            matcher=Matches(leads)
            suppressed=self.marks(db)
            review=[]
            memberships={}
            for member in db.execute("SELECT run_id,review_id,position FROM review_run_items"):
                memberships.setdefault(member["review_id"], {})[member["run_id"]] = member["position"]
            excluded={}
            for entry in db.execute("SELECT id,data,decision FROM review_queue WHERE decision<>'rejected' ORDER BY rowid"):
                raw=json.loads(entry["data"])
                if misattributed_person(raw):
                    excluded[entry["id"]]=entry["decision"]
                elif entry["decision"]=="pending":
                    row=normalize(raw,suppressed)
                    review.append(dict(row,id=entry["id"],runs=memberships.get(entry["id"],{}),
                                       outreach=outreach_contacts(row),**matcher.resolve(row)))
            runs=dic(db.execute("""
                SELECT r.*, COUNT(q.id) AS count,
                       COUNT(CASE WHEN q.decision='pending' THEN 1 END) AS pending
                FROM review_runs r LEFT JOIN review_run_items i ON i.run_id=r.id
                LEFT JOIN review_queue q ON q.id=i.review_id AND q.decision<>'rejected'
                GROUP BY r.id ORDER BY r.rowid DESC
            """))
            earlier=db.execute("""SELECT COUNT(*) FROM review_queue q WHERE decision<>'rejected'
                AND NOT EXISTS (SELECT 1 FROM review_run_items i WHERE i.review_id=q.id)""").fetchone()[0]
            by_run={run["id"]:run for run in runs}
            for review_id,decision in excluded.items():
                run_ids=memberships.get(review_id,{})
                if not run_ids:
                    earlier-=1
                for run_id in run_ids:
                    run=by_run[run_id]
                    run["count"]-=1
                    if decision=="pending":
                        run["pending"]-=1
            if earlier:
                runs.append(dict(id="earlier", kind="earlier", time="", title="Earlier findings", summary="", count=earlier))
            return dict(leads=leads,review=review,runs=runs,history=self.history(db))
        if action in {"project","project-export"}:
            rows=self.project_rows(db,p.get("id"))
            if action=="project":
                return {"rows":rows}
            scope=p.get("scope","outreach")
            if scope not in {"outreach","research"}:
                raise ValueError("Choose outreach or research results.")
            selected=outreach_rows(rows) if scope=="outreach" else rows
            return {"count":len(selected),"csv":export_project_csv(selected)}
        if action=="project-rename":
            title=" ".join(clean(p.get("title"),100).split())
            if not title:
                raise ValueError("Enter a project name.")
            changed=db.execute("UPDATE review_runs SET title=? WHERE id=?",(title,p.get("id")))
            if not changed.rowcount:
                raise ValueError("This search project no longer exists.")
            return {"title":title}
        if action in {"stage","import","import-preview"}:
            rows=csv_rows(p.get("csv")) if action!="stage" else as_list(p.get("rows"))
            ensure_matching_input(rows)
            if action=="import-preview":
                return self.preview(db,rows)
            run = p.get("run")
            if action=="import":
                run = {"id": uid(), "kind": "import", "title": clean(p.get("title"),100)}
            return self.stage(db,rows,run)
        if action=="review":
            return self.review(db,p)
        if action=="save":
            value=p.get("saved")
            if not isinstance(value,bool):
                raise ValueError("Choose a shortlist state.")
            r=self.get_lead(db,p.get("id"))
            if value and not r["usable"]:
                raise ValueError("This record needs a usable channel before shortlisting.")
            db.execute("UPDATE leads SET saved=? WHERE id=?",(value,r["id"]))
            return {"saved":value}
        if action=="edit":
            return self.edit(db,p)
        if action=="export":
            ids=set(as_list(p.get("ids"),10000))
            rows=[r for r in self.leads(db) if r["id"] in ids and r["usable"] and not misattributed_person(r)]
            return {"count":len(rows),"csv":export_csv(rows)}
        if action=="suppress":
            value=clean(p.get("value"),2000)
            if not value:raise ValueError("Enter the value to suppress.")
            self.apply_marks(db,{digest(value)})
            self.event(db,"Suppression","Blocked a contact value across the workspace.")
            return {"suppressed":True}
        if action=="backup":
            return {"backup":{"format":"prospectra-local","version":4,"tables":{t:dic(db.execute(f"SELECT * FROM {t}")) for t in TABLES}}}
        if action=="restore":
            return self.restore(db,p.get("backup"))
        if action=="history":
            pages=[dict(url=safe_url(as_dict(v).get("url")),status=clean(v.get("status"),180)) for v in as_list(p.get("pages",[]),350)]
            self.event(db,clean(p.get("kind")) or "Collection",clean(p.get("summary"),500),pages)
            return {"recorded":True}
        raise ValueError("Unknown workspace action.")

    @staticmethod
    def event(db,kind,summary,pages=None):
        db.execute("INSERT INTO events VALUES (?,?,?,?,?)",(uid(),datetime.now(timezone.utc).isoformat(timespec="seconds"),kind,summary,pack(pages or [])))

    @staticmethod
    def history(db):
        return [dict(r,pages=json.loads(r["pages"])) for r in db.execute("SELECT * FROM events ORDER BY rowid DESC LIMIT 150")]

    @staticmethod
    def marks(db):
        return {r[0] for r in db.execute("SELECT digest FROM suppression")}

    def apply_marks(self,db,marks):
        if not marks:return
        db.executemany("INSERT OR IGNORE INTO suppression VALUES (?)",((d,) for d in marks))
        db.execute("DELETE FROM channels WHERE digest IN (SELECT digest FROM suppression)")
        # Scrub historical queue payloads as well as pending rows. The decision
        # fingerprints remain to prevent the old material from being re-staged.
        for row in db.execute("SELECT id,data FROM review_queue").fetchall():
            data=json.loads(row["data"])
            contacts=[c for c in data["contacts"] if digest(c["value"]) not in marks]
            if len(contacts)!=len(data["contacts"]):
                data["contacts"]=contacts
                data["profile"]=next((c["value"] for c in contacts if c["type"]=="Professional profile"),"")
                db.execute("UPDATE review_queue SET data=? WHERE id=?",(pack(data),row["id"]))

    def leads(self,db):
        shared={}
        personal={}
        for item in db.execute("""SELECT c.company_id,c.lead_id,e.data FROM channels c JOIN evidence e ON e.channel_id=c.id
                WHERE NOT EXISTS (SELECT 1 FROM suppression s WHERE s.digest=c.digest)
                ORDER BY c.rowid,e.rowid"""):
            c=json.loads(item["data"])
            table,k=(personal,item["lead_id"]) if item["lead_id"] else (shared,item["company_id"])
            table.setdefault(k,[]).append(c)
        claims={}
        for claim in db.execute("SELECT lead_id,data FROM claims ORDER BY rowid"):
            claims.setdefault(claim["lead_id"],[]).append(json.loads(claim["data"]))
        sources={}
        for item in db.execute("SELECT lead_id,data FROM record_sources ORDER BY rowid"):
            sources.setdefault(item["lead_id"],[]).append(json.loads(item["data"]))
        rows=[]
        statement="""SELECT l.*,c.name AS company,c.website,c.location,c.sector,c.registry_number,
                    coalesce(p.name,'') AS name FROM leads l JOIN companies c ON c.id=l.company_id
                    LEFT JOIN people p ON p.id=l.person_id ORDER BY l.rowid"""
        for row in db.execute(statement):
            r=dict(row)
            r["source_ids"]=json.loads(r["source_ids"])
            r["contacts"]=[] if r["held"] else shared.get(r["company_id"],[])+personal.get(r["id"],[])
            r["held"]=bool(r["held"])
            r["usable"]=bool(r["contacts"])
            r["saved"]=bool(r["saved"]) and r["usable"]
            r["kind"]="Person" if r["name"] else "Organisation"
            r["profile"]=next((c["value"] for c in r["contacts"] if c["type"]=="Professional profile"),"")
            r["claims"]=claims.get(r["id"],[])
            r["record_sources"]=sources.get(r["id"],[])
            r["role_status"]=next((c["status"] for c in reversed(r["claims"]) if c["role"]==r["role"]),"Unconfirmed")
            rows.append(r)
        return rows

    def get_lead(self,db,lead_id):
        for r in self.leads(db):
            if r["id"]==lead_id:return r
        raise ValueError("The selected lead no longer exists.")

    def project_rows(self, db, run_id):
        if run_id=="earlier":
            entries=db.execute("""SELECT q.* FROM review_queue q WHERE decision<>'rejected'
                AND NOT EXISTS (SELECT 1 FROM review_run_items i WHERE i.review_id=q.id) ORDER BY q.rowid""")
        else:
            run=db.execute("SELECT kind FROM review_runs WHERE id=?",(run_id,)).fetchone()
            if not run:
                raise ValueError("This search project no longer exists.")
            entries=db.execute("""SELECT q.* FROM review_run_items i JOIN review_queue q ON q.id=i.review_id
                WHERE i.run_id=? AND q.decision<>'rejected' ORDER BY i.position""",(run_id,))
        marks=self.marks(db)
        saved={lead["id"]:lead for lead in self.leads(db)}
        rows=[]
        for entry in entries:
            row=normalize(json.loads(entry["data"]),marks)
            if misattributed_person(row):
                continue
            if entry["decision"]=="accepted":
                retained=saved.get(entry["lead_id"],{}).get("contacts",[])
                row["contacts"]=[contact for contact in row["contacts"] if contact in retained]
            rows.append(dict(row,id=entry["id"],decision=entry["decision"],lead_id=entry["lead_id"],
                             outreach=outreach_contacts(row)))
        if run_id!="earlier" and run["kind"]=="research":
            rows.sort(key=lambda row:(not row["outreach"],-(row.get("research_fit") or {}).get("score",0),
                                      row["company"].casefold(),bool(row["name"]),row["name"].casefold()))
        return rows

    def preview(self,db,rows):
        matcher=Matches(self.leads(db))
        suppressed=self.marks(db)|explicit_suppressions(rows)
        for entry in db.execute("SELECT id,data FROM review_queue WHERE decision='pending'"):
            matcher.add(dict(normalize(json.loads(entry["data"]),suppressed),id=entry["id"]))
        out=[]
        identical=set()
        for i,raw in enumerate(rows):
            if raw.get("skip_reason"):
                out.append(dict(company=raw["company"],name=raw.get("name",""),match="excluded",reason=raw["skip_reason"],matches=[]))
                continue
            r=normalize(raw,suppressed)
            info=matcher.resolve(r)
            sign=decision_key(r)
            if sign in identical:
                info.update(match="duplicate",reason="Repeated row in this file.")
            identical.add(sign)
            out.append(dict(company=r["company"],name=r["name"],held=r["held"],**info))
            matcher.add(dict(r,id="preview-"+str(i)))
        return {"rows":out,"total":len(rows)}

    def stage(self,db,rows,run=None):
        self.apply_marks(db,explicit_suppressions(rows))
        marks=self.marks(db)
        ids=[]
        pending=[]
        members=[]
        rejected={decision_key(json.loads(r[0])) for r in db.execute("SELECT data FROM review_queue WHERE decision='rejected'")}
        for raw in rows:
            if raw.get("skip_reason"):continue
            r=normalize(raw,marks)
            if decision_key(r) in rejected:continue
            qid=uid()
            signature=fingerprint(r)
            cursor=db.execute("INSERT OR IGNORE INTO review_queue VALUES (?,?,?,'pending',NULL)",(qid,signature,pack(r)))
            if cursor.rowcount:
                ids.append(qid)
                pending.append(qid)
                members.append(qid)
            elif run:
                prior=db.execute("SELECT id,decision FROM review_queue WHERE fingerprint=? AND decision<>'rejected'",(signature,)).fetchone()
                if prior:
                    members.append(prior["id"])
                    if prior["decision"]=="pending":
                        pending.append(prior["id"])
        run_id=""
        if run:
            run=as_dict(run)
            run_id=clean(run.get("id"),64)
            kind=clean(run.get("kind"),40)
            if not re.fullmatch(r"[0-9a-f]{32}",run_id) or not kind:
                raise ValueError("This review run is invalid.")
            summary=clean(run.get("summary"),500)
            title=" ".join(clean(run.get("title"),100).split())
            now=datetime.now(timezone.utc).isoformat(timespec="seconds")
            append = run.get("append") is True
            upsert = " ON CONFLICT(id) DO UPDATE SET summary=excluded.summary" if append else ""
            db.execute("INSERT INTO review_runs VALUES (?,?,?,?,?)"+upsert,(run_id,kind,now,summary,title))
            start = db.execute("SELECT coalesce(max(position)+1,0) FROM review_run_items WHERE run_id=?",(run_id,)).fetchone()[0]
            db.executemany("INSERT OR IGNORE INTO review_run_items VALUES (?,?,?)",
                          ((run_id,qid,index) for index,qid in enumerate(dict.fromkeys(members),start)))
            if append:
                total_pending = db.execute("""SELECT count(*) FROM review_run_items i JOIN review_queue q ON q.id=i.review_id
                    WHERE i.run_id=? AND q.decision='pending'""",(run_id,)).fetchone()[0]
                return {"ids":ids,"count":len(ids),"pending_count":total_pending,"run_id":run_id,"skipped":len(rows)-len(ids)}
        if ids:self.event(db,"Review",f"Staged {len(ids)} candidate(s).")
        return {"ids":ids,"count":len(ids),"pending_count":len(set(pending)),"run_id":run_id,"skipped":len(rows)-len(ids)}

    def save_contacts(self,db,r,company_id,lead_id):
        for c in r["contacts"]:
            owner=None if c["type"] in COMPANY_CHANNELS else lead_id
            signature=digest(c["value"])
            db.execute("INSERT OR IGNORE INTO channels VALUES (?,?,?,?,?,?)",(uid(),company_id,owner,c["type"],c["value"],signature))
            cid=db.execute("SELECT id FROM channels WHERE company_id=? AND lead_id IS ? AND type=? AND digest=?",(company_id,owner,c["type"],signature)).fetchone()[0]
            db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?)",(cid,pack(c)))

    @staticmethod
    def claim(db,r,lead_id):
        if not r["name"] or not (r["role"] or r.get("relationship")):return
        url=r["role_source_url"] or r["source_url"]
        status="Source-observed" if r["role_source_url"] else "Unconfirmed"
        data=dict(role=r["role"],company=r["company"],url=url,date=r["observed"],status=status,
                  relationship=r["relationship"] or "Employer or assignment",relationship_status=r["relationship_status"])
        db.execute("INSERT OR IGNORE INTO claims VALUES (?,?)",(lead_id,pack(data)))
        for observation in r.get("role_claims", []):
            claim = dict(data, **observation, status="Source-observed")
            db.execute("INSERT OR IGNORE INTO claims VALUES (?,?)",(lead_id,pack(claim)))

    @staticmethod
    def organisation(db,r,force_new=False):
        old=None
        if not force_new:
            candidates=[]
            reg=r["registry_number"]
            host=domain(r["website"])
            supplied=r["source_ids"].get("company_id")
            for org in db.execute("SELECT * FROM companies"):
                if (reg and org["registry_number"] and reg!=org["registry_number"]):continue
                if (host and domain(org["website"]) and host!=domain(org["website"])):continue
                if (reg and reg==org["registry_number"]) or (host and host==domain(org["website"])):
                    candidates.append(org["id"])
            if supplied:
                for item in db.execute("SELECT company_id,source_ids FROM leads"):
                    if json.loads(item["source_ids"]).get("company_id")==supplied:candidates.append(item["company_id"])
            if len(set(candidates))==1:old=candidates[0]
        if old:
            Workspace.fill_company(db,r,old)
            return old
        cid=uid()
        db.execute("INSERT INTO companies VALUES (?,?,?,?,?,?)",(cid,r["company"],r["website"],r["sector"],r["location"],r["registry_number"]))
        return cid

    @staticmethod
    def fill_company(db,r,cid):
        for field in ("website","sector","location","registry_number"):
            if r[field]:db.execute(f"UPDATE companies SET {field}=? WHERE id=? AND {field}=''",(r[field],cid))

    @staticmethod
    def record_source(db,lead_id,row):
        receipt=dict(source=row["source"],url=row["source_url"],date=row["observed"],source_ids=row["source_ids"])
        if row.get("research_fit"):
            receipt["research_fit"] = row["research_fit"]
        db.execute("INSERT OR IGNORE INTO record_sources VALUES (?,?)",(lead_id,pack(receipt)))

    def accept(self,db,r,target=None,force_new=False,same_person=None):
        if target:
            lead_id=target["id"]
            cid=target["company_id"]
            self.fill_company(db,r,cid)
            if not target["role"] and r["role"]:
                db.execute("UPDATE leads SET role=? WHERE id=?",(r["role"],lead_id))
            # A reviewed link retains user edits. A governance hold applies to
            # the matched record, including any inherited company contact route.
            if r["held"]:db.execute("UPDATE leads SET held=1,saved=0 WHERE id=?",(lead_id,))
            ids={**r["source_ids"],**target["source_ids"]}
            db.execute("UPDATE leads SET source_ids=? WHERE id=?",(pack(ids),lead_id))
        else:
            cid=self.organisation(db,r,force_new and not r["name"])
            pid=same_person
            if r["name"] and not pid:
                pid=uid()
                db.execute("INSERT INTO people VALUES (?,?)",(pid,r["name"]))
            lead_id=uid()
            db.execute("INSERT INTO leads VALUES (?,?,?,?,?,?,?,?,?,?)",(lead_id,cid,pid,r["role"],int(r["saved"]),int(r["held"]),
                        r["source"],r["source_url"],pack(r["source_ids"]),r["observed"]))
        self.save_contacts(db,r,cid,lead_id)
        self.claim(db,r,lead_id)
        self.record_source(db,lead_id,r)
        return lead_id

    def review(self,db,p):
        entry=db.execute("SELECT * FROM review_queue WHERE id=?",(p.get("id"),)).fetchone()
        if not entry:raise ValueError("This review item no longer exists.")
        choice=p.get("decision")
        if choice not in {"accept","reject"}:raise ValueError("Accept or reject this candidate.")
        decision={"accept":"accepted","reject":"rejected"}[choice]
        if entry["decision"]==decision:return {"lead_id":entry["lead_id"],"decision":decision}
        if entry["decision"]!="pending":raise ValueError("This candidate was already reviewed.")
        lid=None
        data=entry["data"]
        if choice=="accept":
            raw=json.loads(entry["data"])
            edits=as_dict(p.get("edits",{}))
            for field in ("company","name","website","sector","location","registry_number","role","contacts","profile"):
                if field in edits:raw[field]=edits[field]
            if "contacts" in edits and "profile" not in edits:raw["profile"]=""
            if "role" in edits and edits["role"]!=json.loads(entry["data"])["role"]:raw["role_source_url"]=""
            r=normalize(raw,self.marks(db))
            if misattributed_person(r):
                raise ValueError("This role points to a different employer or a former position. Check the employer and role evidence.")
            leads=self.leads(db)
            match=Matches(leads).resolve(r)
            resolution=p.get("resolution")
            target=None
            if match["match"]=="conflict" and resolution not in {"link","separate"}:
                raise ValueError("Resolve the possible duplicate or role conflict before accepting.")
            if resolution=="link" or (resolution!="separate" and match["match"]=="duplicate"):
                ids=[q["id"] for q in match["matches"]]
                selected=p.get("target_id") if resolution=="link" else ids[0]
                if selected not in ids:raise ValueError("Choose a matching record from the review preview.")
                target=next(q for q in leads if q["id"]==selected)
                if key(target["company"])!=key(r["company"]) and not (domain(target["website"]) and domain(target["website"])==domain(r["website"])):
                    raise ValueError("Keep a separate assignment for a different employer.")
                if any(r[k] and target[k] and r[k]!=target[k] for k in ("registry_number",)) or (domain(r["website"]) and domain(target["website"]) and domain(r["website"])!=domain(target["website"])):
                    raise ValueError("Keep separate assignments for conflicting organisation identifiers.")
            person_id=None
            # A stable person identifier can span employers. Keep a separate
            # lead/assignment at the new organisation under the same person.
            if resolution=="separate" and r["name"]:
                org_ids,person_ids,_,_=Matches.keys(r)
                same_people=set()
                for lid_match in match["matches"]:
                    other=next(row for row in leads if row["id"]==lid_match["id"])
                    other_orgs,other_ids,_,_=Matches.keys(other)
                    personal={tag for tag in person_ids & other_ids if tag[0] in {"source-person","Professional profile","Named work email"}}
                    if personal and not org_ids.intersection(other_orgs) and key(other["company"])!=key(r["company"]):
                        same_people.add(other["person_id"])
                if len(same_people)==1:person_id=same_people.pop()
            lid=self.accept(db,r,target,resolution=="separate",person_id)
            data=pack(r)
        db.execute("UPDATE review_queue SET decision=?,lead_id=?,data=? WHERE id=?",(decision,lid,data,entry["id"]))
        self.event(db,"Review",f"Candidate {decision}.")
        return {"lead_id":lid,"decision":decision}

    def edit(self,db,p):
        original=self.get_lead(db,p.get("id"))
        fields=as_dict(p.get("fields",{}))
        allowed={"company","name","website","role","sector","location"}
        if set(fields)-allowed:raise ValueError("This field cannot be changed through the lead editor.")
        updated=normalize({**original,**fields},self.marks(db))
        if fields.get("website") and not updated["website"]:raise ValueError("Enter a public company website.")
        if bool(original["name"])!=bool(updated["name"]):raise ValueError("Keep the original lead type.")
        for k in ("company","website","sector","location"):
            if k in fields:
                col="name" if k=="company" else k
                db.execute(f"UPDATE companies SET {col}=? WHERE id=?",(updated[k],original["company_id"]))
        if "name" in fields:db.execute("UPDATE people SET name=? WHERE id=?",(updated["name"],original["person_id"]))
        if "role" in fields:
            db.execute("UPDATE leads SET role=? WHERE id=?",(updated["role"],original["id"]))
            updated.update(observed=datetime.now().date().isoformat(),source_url="",role_source_url="",role_claims=[])
            self.claim(db,updated,original["id"])
        self.event(db,"Edit","Updated "+", ".join(sorted(fields))+".")
        return {"lead_id":original["id"]}

    def restore(self,db,backup):
        as_dict(backup)
        if backup.get("version")==1 and isinstance(backup.get("leads"),list):
            rows=as_list(backup["leads"])
            ensure_matching_input(rows)
            for r in rows:
                if r.get("id"):r["source_ids"]={"source_id":r["id"]}
            return dict(self.stage(db,rows),restored=True,legacy=True)
        if backup.get("format")!="prospectra-local" or backup.get("version") not in {2,3,4}:
            raise ValueError("Choose a PROSPECTRA workspace backup.")
        tables=as_dict(backup.get("tables"))
        if backup.get("version")==2 and not RUN_TABLES.intersection(tables):
            tables=dict(tables,review_runs=[],review_run_items=[])
        if backup.get("version") in {2,3} and "review_runs" in tables:
            tables=dict(tables,review_runs=[{"title":"",**as_dict(row)}
                        for row in as_list(tables["review_runs"],200000)])
        if set(tables)==set(TABLES)-{"record_sources"}:
            tables=dict(tables,record_sources=[dict(lead_id=r["id"],data=pack(dict(source=r["source"],url=r["source_url"],date=r["observed"],source_ids=json.loads(r["source_ids"])))) for r in as_list(tables["leads"],200000)])
        if set(tables)!=set(TABLES):raise ValueError("Incomplete workspace backup.")
        existing=self.marks(db)
        for t in reversed(TABLES):db.execute(f"DELETE FROM {t}")
        for t in TABLES:
            cols=[c["name"] for c in db.execute(f"PRAGMA table_info({t})")]
            rows=as_list(tables[t],200000)
            for row in rows:
                if set(as_dict(row))!=set(cols):raise ValueError("Invalid workspace backup columns.")
            db.executemany(f"INSERT INTO {t} VALUES ({','.join('?' for _ in cols)})",([r[col] for col in cols] for r in rows))
        self.validate_restore(db)
        self.apply_marks(db,self.marks(db)|existing)
        self.summarize_legacy_titles(db)
        self.event(db,"Restore","Restored local workspace backup.")
        return {"restored":True}

    def validate_restore(self,db):
        for org in db.execute("SELECT * FROM companies"):
            if not clean(org["name"]) or (org["website"] and safe_url(org["website"])!=org["website"]):raise ValueError("Invalid backup company.")
        for row in db.execute("SELECT * FROM leads"):
            if row["source_url"] and safe_url(row["source_url"])!=row["source_url"]:raise ValueError("Invalid backup source.")
            as_dict(json.loads(row["source_ids"]))
        for row in db.execute("SELECT * FROM review_queue"):
            normalize(json.loads(row["data"]),set())
        for row in db.execute("SELECT * FROM claims"):
            claim=as_dict(json.loads(row["data"]))
            if "role" not in claim or "status" not in claim or (claim.get("url") and not safe_url(claim["url"])):
                raise ValueError("Invalid role claim in backup.")
        for row in db.execute("""SELECT c.*,e.data,l.company_id AS owner_company,l.person_id AS owner_person FROM channels c LEFT JOIN evidence e ON e.channel_id=c.id LEFT JOIN leads l ON l.id=c.lead_id"""):
            c=as_dict(json.loads(row["data"]))
            r=normalize(dict(company="Validation",name="Person" if row["owner_person"] else "",contacts=[c]),set())
            if (not r["contacts"] or r["contacts"][0]!=c or row["type"]!=c["type"] or row["value"]!=c["value"] or row["digest"]!=digest(c["value"])
                or (row["lead_id"] and row["company_id"]!=row["owner_company"]) or (row["lead_id"] is None)!=(c["type"] in COMPANY_CHANNELS)):
                raise ValueError("Invalid channel evidence in backup.")
        for row in db.execute("SELECT data FROM record_sources"):
            receipt=as_dict(json.loads(row["data"]))
            if not {"url","source","date","source_ids"}<=set(receipt) or (receipt["url"] and safe_url(receipt["url"])!=receipt["url"]):
                raise ValueError("Invalid source history in backup.")
            as_dict(receipt["source_ids"])
            normalize_fit(receipt.get("research_fit"))
        if any(not re.fullmatch(r"[0-9a-f]{64}",r[0]) for r in db.execute("SELECT digest FROM suppression")):
            raise ValueError("Invalid suppression record.")
        for row in db.execute("SELECT pages FROM events"):
            for page in as_list(json.loads(row[0]),350):
                if page.get("url") and not safe_url(page["url"]):raise ValueError("Invalid history URL.")
