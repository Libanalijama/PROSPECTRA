"""Input normalization, evidence policy and interoperable CSV formats."""
import csv
from datetime import date
import hashlib
import io
import ipaddress
import json
import re
from urllib.parse import urlsplit, urlunsplit

from analyse_pilot import GENERIC, PERSONAL, fold, same_mailbox_owner

COMPANY_CHANNELS = {"Company inbox", "Department inbox", "Company phone", "Business form"}
PERSON_CHANNELS = {"Named work email", "Predicted work email", "Direct business phone", "Professional profile"}
EMAIL_CONFIDENCE = ("Verified", "Company pattern", "Best guess")
REGISTER_HOST = "find-and-update.company-information.service.gov.uk"
ROLE_ORIGINS = {"Company website", "Companies House", "Web search"}
CHANNEL_TYPES = COMPANY_CHANNELS | PERSON_CHANNELS | {"Unconfirmed phone","Unconfirmed business email"}
EMAIL = re.compile(r"[^@\s<>,;]+@(?:[a-z0-9-]+\.)+[a-z]{2,63}", re.I)
PHONE = re.compile(r"\+?[\d(). \-]{7,35}(?:\s*(?:x|ext\.?)\s*\d{1,7})?", re.I)
COMPANY_NAMES = ("company", "organisation", "organization", "company_name", "listed_company", "company_as_supplied")
SOURCE_IDS = ("source_id", "source_record_ids", "company_id", "person_id", "relationship_ids", "pilot_id")
META = ("company", "name", "role", "website", "sector", "location", "registry_number", "source",
        "source_url", "role_source_url", "observed", "relationship", "relationship_status", "permitted_use", "role_origin")
CSV_COLUMNS = ["lead_id", "company", "name", "role", "website", "location", "sector", "registry_number",
               "company_email", "company_phone", "company_phone_offices", "named_work_email", "direct_business_phone", "unconfirmed_phone",
               "business_form", "linkedin", "source_url", "contact_evidence_json", "role_claims_json",
               "source_ids_json", "role_status", "unconfirmed_business_email", "record_sources_json",
               "predicted_work_email", "email_confidence", "mobile_phone", "tps_status"]

def clean(value, limit=300):
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)):
        raise ValueError("Expected a text field.")
    return str(value).replace("\x00", "").strip()[:limit]

def key(value):
    return " ".join(value.casefold().split())

def safe_url(value, add_scheme=False):
    value = clean(value, 2000)
    if not value:
        return ""
    if add_scheme and "://" not in value:
        value = "https://" + value
    try:
        u = urlsplit(value)
        h = (u.hostname or "").lower().rstrip(".")
        if (u.scheme not in {"http","https"} or u.username or u.password or u.port not in (None,80,443)
                or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}", h)
                or h.endswith((".internal", ".local", ".localhost")) or re.search(r"[\s\\\x00-\x1f]", value)):
            return ""
        try:
            ipaddress.ip_address(h)
            return ""
        except ValueError:
            pass
        return urlunsplit((u.scheme, h, u.path or "/", u.query, ""))
    except ValueError:
        return ""

def domain(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")

def person_source(url):
    path = urlsplit(url).path.casefold()
    return not re.search(r"/(?:blogs?|news|resources|case-stud(?:y|ies)|case-histor(?:y|ies)|"
                         r"client-stories|success-stories|testimonials?|reviews?|portfolio|clients)(?:/|$)", path)


def employer_mismatch(role, company, website):
    claim = re.search(r"\b(?:at)\s+(.+)$", role, re.I)
    if not claim:
        claim = re.search(r"\b(?:co[- ]?founder|founder|owner|ceo|president)\s+of\s+(.+)$", role, re.I)
    if not claim:
        return False

    def brand(value):
        return re.sub(r"\b(?:ltd|limited|inc|llc|plc)\b|\s", "", fold(value))

    claimed = brand(claim[1])
    aliases = {brand(company), brand(domain(website).split(".")[0])}
    return bool(claimed and claimed not in aliases)


def misattributed_person(row):
    role = row.get("role","")
    return bool(row.get("name") and (re.match(r"^(?:former|previous|retired)\b|^ex-",role,re.I)
                or employer_mismatch(role,row["company"],row.get("website",""))))


def trusted_role(row, host):
    """A role must come from the company's own site, the official register, or a grounded web result."""
    role_url = row.get("role_source_url") or ""
    origin = row.get("role_origin") or ""
    if not (row.get("role") and host and role_url):
        return False
    if origin == "Companies House":
        return domain(role_url) == REGISTER_HOST
    if origin == "Web search":
        return True
    return domain(role_url)==host and person_source(role_url)


def web_result(contact):
    return contact.get("source_type") == "Web search result"


def outreach_contacts(row):
    named = bool(row.get("name"))
    host = domain(row.get("website",""))
    if row.get("held") or misattributed_person(row):
        return []
    if named and not trusted_role(row, host):
        return []
    types = {"Named work email", "Predicted work email", "Direct business phone"} if named else COMPANY_CHANNELS - {"Business form"}
    def email_owner(c):
        if c["type"] not in {"Named work email", "Predicted work email"}:
            return True
        if domain("https://" + c["value"].rsplit("@",1)[-1])!=host:
            return False
        return c["type"]=="Predicted work email" or same_mailbox_owner(c["value"],row["name"])
    return [c for c in row["contacts"] if c["type"] in types and c.get("url")
            and c.get("ownership")!="Unconfirmed"
            and (c["type"]=="Predicted work email" or re.search(r"published|source.attributed", c.get("status",""), re.I))
            and (not named or c["type"]=="Predicted work email" or web_result(c)
                 or (domain(c["url"])==host and person_source(c["url"])))
            and email_owner(c)]


def outreach_rows(rows):
    unique = {}
    for row in rows:
        contacts = outreach_contacts(row)
        if not contacts:
            continue
        employer = domain(row["website"]) or fold(row["company"])
        identity = (employer, fold(row["name"]))
        if identity not in unique or (row["decision"]=="accepted" and unique[identity]["decision"]!="accepted"):
            unique[identity] = dict(row,contacts=list(contacts))
        elif row["decision"]==unique[identity]["decision"]:
            prior = unique[identity]["contacts"]
            prior.extend(c for c in contacts if c not in prior)
    return list(unique.values())


def profile_url(value):
    url = safe_url(value, True)
    if url:
        u = urlsplit(url)
        if (u.hostname == "linkedin.com" or u.hostname.endswith(".linkedin.com")) and re.fullmatch(r"/in/[^/ ?#]+/?",u.path,re.I):
            return "https://www.linkedin.com" + u.path.rstrip("/")
    return ""

def norm_value(value):
    v = clean(value,2000)
    if PHONE.fullmatch(v):
        # National formatting and an optional parenthesized trunk prefix should
        # not offer a way to reintroduce a suppressed international number.
        v = re.sub(r"^(\+\d{1,3})\s*\(0\)",r"\1",v)
        return re.sub(r"\D","",v)
    return key(profile_url(v) or v)

def digest(value):
    return hashlib.sha256(norm_value(value).encode()).hexdigest()

def restricted(value):
    if isinstance(value,bool):
        return value
    v = key(clean(value,400))
    if not v or v in {"no","false","none","0","n/a","unknown","unconfirmed","not assessed","unchecked"}:
        return False
    v = re.sub(r"\b(?:not suppressed|no suppression(?: recorded| supplied)?|not restricted|no restrictions?|no contact restrictions?|unrestricted|not prohibited|no explicit restriction)\b","",v)
    return v in {"true","yes","1"} or bool(re.search(r"\b(?:suppressed|suppress|restricted|restriction|hold|prohibited|blocked|disallowed|withdrawn|do not (?:contact|use|call|email)|opt(?:ed)?[ -]?out|denied)\b",v))

def blocked_row(row):
    return any(restricted(row.get(k)) for k in ("suppressed","suppression_status","restricted","restriction","contact_restriction","permitted_use","lawful_use_status","permission_status"))

def as_dict(value):
    if not isinstance(value,dict):
        raise ValueError("Expected an object.")
    return value

def as_list(value,limit=10000):
    if not isinstance(value,list) or len(value)>limit:
        raise ValueError(f"Expected a list containing up to {limit:,} items.")
    return value

def phone_line(value):
    """UK mobiles start 07 (or +44 7). Everything else is treated as a landline."""
    number = re.sub(r"\D", "", re.sub(r"\(0\)", "", value))
    if number.startswith("44"):
        number = "0" + number[2:]
    return "Mobile" if number.startswith("07") and len(number) == 11 else "Landline" if number.startswith("0") else ""


def uk_phone(value):
    number = re.sub(r"\D", "", value)
    return number.startswith(("0", "44"))


def normalized_contact(raw, row, suppressed):
    c=as_dict(raw)
    t=clean(c.get("type"))
    value=clean(c.get("value"),2000)
    if t not in CHANNEL_TYPES or not value or blocked_row(c) or restricted(c.get("status")) or digest(value) in suppressed:
        return None
    if t in PERSON_CHANNELS and not row["name"]:
        return None
    if t in {"Company inbox","Department inbox","Named work email","Predicted work email","Unconfirmed business email"}:
        value=value.casefold()
        if not EMAIL.fullmatch(value) or value.rsplit("@",1)[-1] in PERSONAL:
            return None
    elif t in {"Direct business phone","Company phone","Unconfirmed phone"}:
        if not PHONE.fullmatch(value) or not 7<=len(re.sub(r"\D","",value))<=23:
            return None
    elif t=="Professional profile":
        value=profile_url(value)
    elif t=="Business form":
        value=safe_url(value)
    if not value or digest(value) in suppressed:
        return None
    url=safe_url(c.get("url"))
    status=clean(c.get("status")) or "Supplied; unconfirmed"
    predicted = t=="Predicted work email"
    if predicted and not url:
        return None
    # A label in a spreadsheet is not evidence of direct phone ownership.
    public = bool(url and re.search(r"published|source.attributed", status,re.I))
    if t=="Direct business phone" and not public:
        t="Unconfirmed phone"
    ownership=clean(c.get("ownership") or c.get("ownership_status")) if public else ""
    scope="company" if t in COMPANY_CHANNELS else "person" if row["name"] else "unconfirmed"
    if predicted:
        ownership = "Predicted for named person"
    evidence = dict(type=t,value=value,url=url,date=clean(c.get("date") or row["observed"],32),status=status if public or predicted else "Supplied; unconfirmed",
        source_type=clean(c.get("source_type") or row["source"]),scope=scope,format="Valid syntax",
        ownership=ownership or ("Published attribution" if public else "Unconfirmed"),
        deliverability=clean(c.get("deliverability"),80) or "Unchecked" if predicted else "Unchecked",
        permitted_use=clean(c.get("permitted_use") or row.get("permitted_use")) or "Unassessed",
        excerpt=clean(c.get("excerpt"),500),source_ref=clean(c.get("source_ref")),source_lines=clean(c.get("source_lines")),licence_scope=clean(c.get("licence_scope")) or "Unassessed")
    if t=="Company phone" and public and (office := " ".join(clean(c.get("office"),45).split())):
        evidence["office"] = office
    if predicted:
        confidence = clean(c.get("confidence"),40)
        evidence["confidence"] = confidence if confidence in EMAIL_CONFIDENCE else "Best guess"
    if "phone" in t.casefold() and (line := phone_line(value)):
        evidence["line"] = line
    return evidence

FIT_LABELS = {"Industry", "Location", "Buyer role", "Buyer workflow", "Buying signal"}


def normalize_fit(raw):
    if raw is None:
        return None
    raw = as_dict(raw)
    possible = raw.get("possible")
    score = raw.get("score")
    if type(score) is not int or type(possible) is not int or not 0 <= score <= possible <= 10:
        raise ValueError("Invalid lead fit scores.")
    mode = clean(raw.get("mode"), 50)
    matches = []
    for item in as_list(raw.get("matches"), 5):
        item = as_dict(item)
        url = safe_url(item.get("url"))
        label = clean(item.get("criterion"), 35)
        if url and label in FIT_LABELS:
            matches.append(dict(criterion=label, url=url, term=clean(item.get("term"), 75), text=clean(item.get("text"), 240)))
    return {"possible": possible, "score": score, "matches": matches, "mode": mode}


def normalize(raw,suppressed):
    as_dict(raw)
    r={f:clean(raw.get(f),2000 if f.endswith("url") or f=="website" else 300) for f in META}
    if not r["company"]:
        raise ValueError("Each record needs a company name.")
    r["website"]=safe_url(r["website"],True)
    r["source_url"]=safe_url(r["source_url"])
    r["role_source_url"]=safe_url(r["role_source_url"])
    r["role_claims"] = []
    for claim in as_list(raw.get("role_claims", []), 100):
        claim = as_dict(claim)
        role = clean(claim.get("role"))
        url = safe_url(claim.get("url"))
        observed = clean(claim.get("date"), 32)
        if role and url and observed:
            value = {"role": role, "url": url, "date": observed}
            if value not in r["role_claims"]:
                r["role_claims"].append(value)
    r["source"]=r["source"] or "Added locally"
    if r["role_origin"] not in ROLE_ORIGINS:
        r["role_origin"]=""
    r["observed"]=r["observed"] or date.today().isoformat()
    r["registry_number"]=r["registry_number"].upper()
    r["source_ids"]={k:clean(v,1000) for k,v in as_dict(raw.get("source_ids") or {}).items() if k in SOURCE_IDS and v}
    r["held"]=blocked_row(raw) or raw.get("held") is True
    r["contacts"]=[]
    r["saved"]=raw.get("saved") is True
    fit = normalize_fit(raw.get("research_fit"))
    if fit:
        r["research_fit"] = fit
    contacts=list(as_list(raw.get("contacts",[]),500))
    if raw.get("profile") and not any(as_dict(c).get("type")=="Professional profile" and profile_url(c.get("value"))==profile_url(raw["profile"]) for c in contacts):
        contacts.append({"type":"Professional profile","value":raw["profile"]})
    if not r["held"]:
        for c in contacts:
            contact=normalized_contact(c,r,suppressed)
            if contact and contact not in r["contacts"]:
                r["contacts"].append(contact)
    r["profile"]=next((c["value"] for c in r["contacts"] if c["type"]=="Professional profile"),"")
    return r

def parsed_json(value, default, field):
    if not value:
        return default
    try:
        return json.loads(value)
    except (ValueError,TypeError):
        raise ValueError(f"Invalid JSON in {field}.") from None

def split_values(value):
    return [v.strip() for v in re.split(r"[|;\n]+",value) if v.strip()]

def csv_rows(contents):
    if not isinstance(contents,str) or len(contents)>12_000_000:
        raise ValueError("Choose a UTF-8 CSV under 12 MB.")
    reader=csv.DictReader(io.StringIO(contents.lstrip("\ufeff"),newline=""),strict=True)
    headers=[re.sub(r"[^a-z0-9]+","_",h.strip().lower()).strip("_") for h in (reader.fieldnames or [])]
    if not any(h in COMPANY_NAMES for h in headers):
        raise ValueError("Include a Company or Organisation column in the first row.")
    named_headers = [heading for heading in headers if heading]
    if len(set(named_headers)) != len(named_headers):
        raise ValueError("Use a unique heading for each labelled column.")
    # Workbook exports sometimes include an unlabelled index or formatting column.
    reader.fieldnames = [heading or f"__unused_{i}" for i, heading in enumerate(headers)]
    out=[]
    try:
        for q in reader:
            if None in q:
                raise ValueError(f"Too many cells on CSV line {reader.line_num}.")
            if not any(q.values()):
                continue
            def get(*keys):
                v=next((str(q[k]).strip() for k in keys if q.get(k)),"")
                return v[1:] if re.match(r"^'(?=[=+\-@'])",v) else v
            r=dict(company=get(*COMPANY_NAMES),name=get("name","full_name","contact_name","person"),
                role=get("role","role_as_supplied","source_title","title"),website=get("website","website_as_supplied","company_website"),
                sector=get("sector","company_industry","industry"),location=get("location","person_location_as_supplied","company_country"),
                registry_number=get("registry_number","company_number"),profile=get("linkedin","personal_linkedin","personal_linkedin_profile","professional_profile","professional_profile_candidate"),
                source_url=get("source_url","record_source_url"),role_source_url=get("role_source_url"),
                source="CSV import",observed=get("last_source_observation_date","source_observation_date","date_observed"),
                relationship=get("relationship_type"),relationship_status=get("relationship_status","source_relationship_status"),permitted_use=get("lawful_use_status","permission_status"),
                suppression_status=get("suppression_status","suppressed"),contact_restriction=get("contact_restriction","restricted"),
                source_ids=as_dict(parsed_json(get("source_ids_json"),{},"source_ids_json")))
            r["source_ids"]={**{k:get(k) for k in SOURCE_IDS if get(k)},**r["source_ids"]}
            if get("lead_id","id"):
                r["source_ids"].setdefault("source_id",get("lead_id","id"))
            if {"channel_type","value","review_state","source_kind"}.issubset(headers):
                state=get("review_state").casefold()
                if state.startswith("rejected"):
                    r["skip_reason"]="Rejected in prior source review."
                verified=state.startswith("manually confirmed") and bool(safe_url(r["source_url"]))
                kind=get("channel_type")
                scope=get("source_scope").casefold()
                if kind=="Direct business phone" and not (verified and r["name"] and "direct" in scope and ("person" in scope or "named" in scope)):
                    kind="Unconfirmed phone"
                if kind=="Named work email" and not (r["name"] and ("name" in scope or "person" in scope)):
                    verified=False
                r["observed"]=get("checked_on") or r["observed"]
                r["source"]=get("source_kind") or "CSV import"
                r["contacts"]=[dict(type=kind,value=get("value"),url=r["source_url"],date=r["observed"],
                    status="Published; manually confirmed" if verified else "Supplied; unconfirmed",
                    source_type=r["source"],source_ref=get("source_ref"),source_lines=get("source_lines"),
                    ownership_status=get("source_scope") if verified else "Unconfirmed")]
                if r["source"]=="Official organisation website" and safe_url(r["source_url"]):
                    u=urlsplit(r["source_url"])
                    r["website"]=urlunsplit((u.scheme,u.netloc,"/","",""))
                if kind in COMPANY_CHANNELS:
                    r["name"]=""
                    r["source_ids"].pop("source_id",None)
                    r["source_ids"].pop("person_id",None)
                out.append(r)
                if len(out)>10000:
                    raise ValueError("Import up to 10,000 rows per file.")
                continue
            evidence=as_list(parsed_json(get("contact_evidence_json"),[],"contact_evidence_json"),500)
            r["contacts"]=list(evidence)
            present={norm_value(as_dict(c).get("value")) for c in evidence}
            fields=[
                ("Company inbox",get("company_email","company_inbox","company_or_department_email","organisation_email_supplied")),
                ("Company phone",get("company_phone","organisation_phone_supplied","office_phone")),
                ("Named work email",get("named_work_email","named_work_email_supplied","work_email","business_email") if r["name"] else ""),
                ("Unconfirmed business email",get("other_email_unconfirmed","unconfirmed_business_email")),
                ("Company inbox",get("email","work_email","business_email") if not r["name"] else ""),
                ("Direct business phone",get("direct_business_phone","published_direct_dial_supplied","direct_phone")),
                ("Unconfirmed phone",get("phone","other_phone_as_supplied","other_phone_unconfirmed","unconfirmed_phone")),
                ("Business form",get("business_form"))]
            specific={norm_value(v) for typ,s in fields for v in split_values(s)}
            for addr in split_values(get("work_or_company_inbox")):
                if norm_value(addr) not in specific:
                    typ="Company inbox" if GENERIC.fullmatch(addr.split("@")[0]) else "Unconfirmed business email"
                    fields.append((typ,addr))
            for typ,values in fields:
                for value in split_values(values):
                    if norm_value(value) not in present:
                        r["contacts"].append({"type":typ,"value":value,"url":r["source_url"]})
            out.append(r)
            if len(out)>10000:
                raise ValueError("Import up to 10,000 rows per file.")
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV on line {reader.line_num}: {exc}") from None
    return out

def safe_cell(value):
    s=str(value)
    return "'"+s if re.search(r"^\s*[=+@'\-]|^[\t\r\n]",s) else s

def phone_office_summary(contacts):
    return " | ".join(dict.fromkeys(f'{c["office"]} office ({c["value"]})' for c in contacts
                                  if c["type"]=="Company phone" and c.get("office")))

def contact_summary(contacts):
    """Plain columns for the email confidence, mobile numbers and the TPS reminder."""
    named = [c for c in contacts if c["type"]=="Named work email"]
    predicted = [c for c in contacts if c["type"]=="Predicted work email"]
    phones = [c for c in contacts if "phone" in c["type"].casefold()]
    confidence = "Published" if named else " | ".join(dict.fromkeys(c.get("confidence","Best guess") for c in predicted))
    return {"predicted_work_email": " | ".join(dict.fromkeys(c["value"] for c in predicted)),
            "email_confidence": confidence,
            "mobile_phone": " | ".join(dict.fromkeys(c["value"] for c in phones if c.get("line")=="Mobile")),
            # PECR: screen UK numbers against the TPS/CTPS registers before any marketing call.
            "tps_status": "Not checked" if any(uk_phone(c["value"]) for c in phones) else ""}


def export_csv(rows):
    buf=io.StringIO(newline="")
    writer=csv.DictWriter(buf,CSV_COLUMNS,quoting=csv.QUOTE_ALL)
    writer.writeheader()
    for r in rows:
        def channels(*types):
            return " | ".join(dict.fromkeys(c["value"] for c in r["contacts"] if c["type"] in types))
        line={k:r.get(k,"") for k in CSV_COLUMNS}
        line.update(lead_id=r["id"],company_email=channels("Company inbox","Department inbox"),company_phone=channels("Company phone"),
            company_phone_offices=phone_office_summary(r["contacts"]),
            named_work_email=channels("Named work email"),direct_business_phone=channels("Direct business phone"),
            unconfirmed_phone=channels("Unconfirmed phone"),unconfirmed_business_email=channels("Unconfirmed business email"),record_sources_json=json.dumps(r["record_sources"],ensure_ascii=False),business_form=channels("Business form"),linkedin=channels("Professional profile"),
            contact_evidence_json=json.dumps(r["contacts"],ensure_ascii=False),role_claims_json=json.dumps(r["claims"],ensure_ascii=False),
            source_ids_json=json.dumps(r["source_ids"],ensure_ascii=False),role_status=r["role_status"],
            **contact_summary(r["contacts"]))
        writer.writerow({k:safe_cell(v) for k,v in line.items()})
    return "\ufeff"+buf.getvalue()


def export_project_csv(rows):
    fields = ("company", "name", "role", "contact_scope", "named_work_email", "predicted_work_email", "email_confidence",
              "mobile_phone", "direct_business_phone", "tps_status", "company_email", "company_phone", "company_phone_offices",
              "email_sources", "phone_sources", "role_source_url", "role_origin",
              "website", "location", "sector", "review_status", "business_form", "linkedin", "source_url", "contact_evidence_json")
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fields, quoting=csv.QUOTE_ALL)
    writer.writeheader()
    for row in rows:
        contacts = [c for c in row["contacts"] if c["url"] and c["ownership"] != "Unconfirmed"]

        def join(field, *types):
            return " | ".join(dict.fromkeys(c[field] for c in contacts if c["type"] in types))

        line = {key: row.get(key, "") for key in fields}
        scope = "Named person" if row["name"] else "Company (shared)"
        line.update(review_status=row["decision"], contact_scope=scope if outreach_contacts(row) else "Research only",
                    company_email=join("value", "Company inbox", "Department inbox"),
                    named_work_email=join("value", "Named work email"), company_phone=join("value", "Company phone"),
                    company_phone_offices=phone_office_summary(contacts),
                    direct_business_phone=join("value", "Direct business phone"),
                    business_form=join("value", "Business form"), linkedin=join("value", "Professional profile"),
                    email_sources=join("url", "Company inbox", "Department inbox", "Named work email", "Predicted work email"),
                    phone_sources=join("url", "Company phone", "Direct business phone"),
                    **contact_summary(contacts),
                    contact_evidence_json=json.dumps([
                        {key:c[key] for key in ("type","value","url","date","status","office","line","confidence","deliverability")
                         if key in c} for c in contacts
                    ], ensure_ascii=False))
        writer.writerow({key: safe_cell(value) for key, value in line.items()})
    return "\ufeff" + buf.getvalue()
