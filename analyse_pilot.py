"""Match contact details in public source text against private PROSPECTRA leads."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote, urlsplit

PERSONAL = set("gmail.com googlemail.com hotmail.com hotmail.co.uk outlook.com live.com live.co.uk aol.com icloud.com me.com yahoo.com yahoo.co.uk proton.me protonmail.com gmx.com mail.com msn.com".split())
GENERIC = re.compile(r"^(?:info|hello|office|studio|new[._-]?business|enquiries|inquiries|contact|admin|reception|mail|team|general|london|sales|salesuk|uk|publicity|press(?:[._-]?office)?|media|pr|business|marketing|advertising|advertise|production|partnerships?|brands?|commercial|licensing|distribution|book(?:ing|ings)|submissions?|talent|support|customerservices?|investors?|investorrelations?|managementpa|general[._-]?enquiries|sales[._-]?team|advertisingsales)(?:[._-][a-z]+)?$",re.I)
ADMIN = re.compile(r"^(?:privacy|dpo|legal|gdpr|report|complaints?|customer|support|accessibility|security|careers|jobs|recruitment|investor|abuse|copyright|dmca|submissions?)", re.I)
PRIVACY_LOCAL = re.compile(r"privacy|delete personal|cookie|data protection|fraud|terms of use|press release distribution|investor relations|advertiser billing|tax id|demo form field",re.I)
SOURCE_PATH_EXCLUSION = re.compile(r"/(?:privacy(?:-policy)?|terms(?:[-_][^/?]+)?|cookie-policy|legal/(?:privacy|terms)|complaints-process)(?:[/?#]|$)|/vendor-information\b", re.I)
EMAIL = re.compile(r"(?<![\w.%+-])[a-z0-9._%+\-&]+@[a-z0-9.-]+\.[a-z]{2,24}\b",re.I)
PHONE = re.compile(r"(?<![\w+])(?:\+\s*44\s*(?:\(0\)\s*)?|(?:\(0|0)[1235789])(?:(?:[\s().-]*\d)){8,11}(?!\d)",re.I)
IGNORED_LINE = re.compile(r"\[Input:|@example\.|@work\.com|@email\.com|\[Search|Powered by|^\s*[^\s]+@sentry|mailto:\?|Lorem ipsum",re.I)
DIRECT_CUE = re.compile(r"\b(?:direct (?:dial|line|phone|telephone)|mobile|cell)\b",re.I)
UK_CUE = re.compile(r"London|England|Scotland|Wales|United Kingdom|Kensington|Soho|\bUK\b|Bristol|Cardiff|Manchester|Glasgow|Edinburgh|Belfast",re.I)
ROUTE_CUE = re.compile(r"\b(?:tel(?:ephone)?|phone|call|switchboard|enquiries|office|contact|london|reception)\b",re.I)
NANP_PHONE = re.compile(r"(?<![\w+])(?:\+1[2-9]\d{2}[2-9]\d{6}|"
                        r"(?:\+1[ .-]*)?(?:\([2-9]\d{2}\)[ .-]*|[2-9]\d{2}[ .-]+)"
                        r"[2-9]\d{2}[ .-]+\d{4})(?!\d)")
NANP_ADDRESS = re.compile(
    r",\s*(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|"
    r"NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\s+\d{5}\b"
    r"|\b(?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)\s+[A-Z]\d[A-Z] ?\d[A-Z]\d\b"
)
FORM_ROLE = re.compile(r"business|general|advertis|commercial|partner|sales|production|commissioning|press|media",re.I)
FORM_INPUT = re.compile(r"\[Input:|\[Button: ?Submit|\bcontact form\b|\bget in touch form\b|\bcontact sales\b.*?(?:demo|form)",re.I)
OFFICE_PREFIX = re.compile(r"^(.*?)\s+(?:office|branch)(?:\s+(?:tel(?:ephone)?|phone))?\s*[:|–—-]?\s*$", re.I)
ADDRESS_FOLLOWUP = re.compile(r"(?:view (?:on )?map|directions|get directions|tel(?:ephone)?|phone|call us)[:.]?", re.I)

def reg(value):
    """Restrict collection and contact ownership to the supplied host and its www alias."""
    return value.lower().strip(".").removeprefix("www.")


def fold(value):
    return " ".join(re.findall(r"[^\W_]+","".join(c for c in unicodedata.normalize("NFKD",value.casefold()) if not unicodedata.combining(c))))

def plain(line):
    line=re.sub(r"【\d+†([^】]+)】",r"\1",line)
    line=re.sub(r"\s*\(mailto:", " (",line,flags=re.I)
    return unquote(line.replace("<br>"," · ").replace("**","")).strip()

def contact_slug(value):
    return re.sub(r"[^a-z]","",fold(value))

def uk_phone(value):
    text=re.sub(r"^\+\s*44\s*\(0\)"," +44",value.strip())
    digits=re.sub(r"\D","",text)
    if text.strip().startswith("+"):
        if not digits.startswith("44"):return ""
        digits=digits[2:]
    elif digits.startswith("0"):digits=digits[1:]
    else:return ""
    if len(digits)!=10 or not re.match(r"[1235789]",digits) or digits.startswith("7700900") or len(set(digits))<4:return ""
    return "+44"+digits


def office_name(value):
    words = value.split()
    if (1 <= len(words) <= 4 and len(value) <= 45 and all(
            re.fullmatch(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", word)
            and (word[0].isupper() or (i and word in {"of", "on", "upon", "the", "de"}))
            for i, word in enumerate(words))):
        return value
    return ""


def office_context(page, rows, index, phone_start):
    """Use an explicit phone label or an adjacent heading and address on the source."""
    inline = OFFICE_PREFIX.fullmatch(rows[index][1][:phone_start])
    if inline and (office := office_name(inline.group(1))):
        return office, rows[index][0]
    nearby = rows[max(0, index - 5):index]
    tags = page.get("contact_context", {})
    for offset in range(len(nearby) - 1, 0, -1):
        number, address = nearby[offset]
        if tags.get(number) != "address":
            if not ADDRESS_FOLLOWUP.fullmatch(address):
                break
            continue
        name_line, heading = nearby[offset - 1]
        office = office_name(re.sub(r"\s+(?:office|branch)$", "", heading, flags=re.I))
        if (office and tags.get(name_line, "").startswith("h") and len(address) <= 180
                and re.search(r"\b" + re.escape(fold(office)) + r"\b", fold(address))):
            return office, name_line
        break
    return "", None


def company_phone_record(page, rows, index, match, phone):
    # On a line with several distinct numbers, require an unambiguous single value.
    text = rows[index][1]
    candidates = {uk_phone(m.group()) for m in PHONE.finditer(text)}
    candidates.update("+1" + re.sub(r"\D", "", m.group())[-10:] for m in NANP_PHONE.finditer(text)
                      if m.group().startswith("+1") or phone.startswith("+1"))
    candidates.discard("")
    office, start = office_context(page, rows, index, match.start()) if len(candidates) <= 1 else ("", None)
    return record(page, "Company phone", phone, rows[index][0], start,
                  scope="Published company telephone", office=office)


def north_american_phone_routes(page, rows, people, source_domain, relevant):
    north_america = source_domain.endswith((".us", ".ca")) or any(NANP_ADDRESS.search(text) for _, text in rows)
    for i, (line, text) in enumerate(rows):
        if IGNORED_LINE.search(text) or PRIVATE_ROUTE.search(text) or PRIVACY_LOCAL.search(text):
            continue
        context = " ".join(value for _, value in rows[max(0, i - 2):i + 1])
        if (DIRECT_CUE.search(text) or re.search(r"\bfax\b", context, re.I)
                or any(row_contains_name(text, person["full_name"]) for person in people)):
            continue
        if not (relevant or ROUTE_CUE.search(context) or re.search(r"speak with|talk to", context, re.I)):
            continue
        for match in NANP_PHONE.finditer(text):
            digits = re.sub(r"\D", "", match.group())[-10:]
            if (north_america or match.group().startswith("+1")) and not re.fullmatch(r"\d{3}55501\d{2}", digits):
                yield company_phone_record(page, rows, i, match, "+1" + digits)

def kind_for_inbox(text):
    local=text.split("@")[0].lower()
    if ADMIN.match(local):return ""
    if re.match(r"(?:team|booking|sales|press|partnership|PR|media|licensing|brand|commercial|advertis|distribution|production|publicity)",local,re.I):
        return "Department inbox"
    return "Company inbox"

def lines_for(page):
    rows=[]
    for seq,raw in enumerate(page["text"].splitlines(),1):
        m=re.match(r"^L(\d+):\s*(.*)$",raw)
        text=plain(m[2] if m else raw)
        if not text or text.startswith(("http://","https://")):continue
        rows.append((int(m[1]) if m else seq,text))
    return rows

def row_contains_name(text,name):
    return bool(re.search(r"(?:^| )"+re.escape(fold(name))+r"(?: |$)",fold(text)))

def same_mailbox_owner(address,person):
    bits=fold(person).split()
    if len(bits)<2:return False
    local=contact_slug(address.split("@")[0])
    first,last=bits[0],bits[-1]
    return bool(local in {first,last,first[0]+last,first+last,first+last[0],first[0]+last[0]})

def supporting_person(lines,index,people,value,phone=False):
    current=lines[index][1]
    local=lines[max(0,index-4):index+1]
    if phone:
        matches=[p for p in people if row_contains_name(current,p["full_name"])]
        if not matches and DIRECT_CUE.search(current):
            # A direct label alone cannot bind a phone across neighbouring people cards.
            previous = local[-2][1] if len(local) >= 2 else ""
            matches = [p for p in people if fold(previous) == fold(p["full_name"])]
        matches=[p for p in matches if not re.search(r"\b(?:office|reception|switchboard|main|fax)\b",current,re.I)]
        if len(matches)==1:return matches[0],local[0][0] if not row_contains_name(current,matches[0]["full_name"]) else lines[index][0]
        return None,None
    candidates=[]
    for ix in range(len(local)-1,-1,-1):
        n,txt=local[ix]
        if "|" in txt and txt.count("@")>1:continue
        for p in people:
            if row_contains_name(txt,p["full_name"]) and same_mailbox_owner(value,p["full_name"]):
                candidates.append((p,n))
        if candidates:break
    uniq={p["lead_id"] for p,_ in candidates}
    if len(uniq)==1:return candidates[0]
    return None,None

def record(page,kind,value,line,last_line=None,person=None,scope="",office=""):
    route = dict(company_id=page["company_id"],lead_id=person["lead_id"] if person else "",
        full_name=person["full_name"] if person else "",channel_type=kind,value=value,
        source_kind="Public industry directory" if page.get("directory_target") else "Official organisation website",
        source_url=page["url"],source_ref=page.get("source_ref",""),
        source_lines=str(line) if last_line is None or line==last_line else f"{last_line}–{line}",
        source_scope=scope,validation_status="Publicly listed; delivery and marketing permission untested")
    if office:
        route["office"] = office
    return route

def directory_rows(page,people,domains,rows):
    result=[]
    target=fold(page["directory_target"])
    for l,text in rows:
        if len(text.split("|"))<4:continue
        cells=text.split("|")
        if not fold(cells[1]).startswith(target):continue
        for match in EMAIL.finditer(cells[1]):
            addr=match[0].lower()
            domain=reg(addr.rsplit("@",1)[-1])
            typ=kind_for_inbox(addr)
            if typ and domain in domains and GENERIC.fullmatch(addr.split("@")[0]):
                result.append(record(page,typ,addr,l,scope="Directory organisation listing"))
        for match in PHONE.finditer(cells[1]):
            val=uk_phone(match[0])
            if val and not val.startswith("+447"):
                result.append(record(page,"Company phone",val,l,scope="Directory organisation listing"))
        for match in EMAIL.finditer(cells[2]):
            addr=match[0].lower()
            domain=reg(addr.rsplit("@",1)[-1])
            previous=cells[2][:match.start()].split(" · ")[-2:-1]
            people_match=[p for p in people if previous and row_contains_name(previous[0],p["full_name"]) and same_mailbox_owner(addr,p["full_name"])]
            if domain in domains and len(people_match)==1:
                result.append(record(page,"Named work email",addr,l,person=people_match[0],scope="Named person in directory row"))
    return result

def collect(page,people,organisation):
    rows=lines_for(page)
    if not rows or SOURCE_PATH_EXCLUSION.search(page["url"]):return []
    domains=set(organisation["domains"])
    source_domain=reg(urlsplit(page["url"]).hostname or "")
    if page.get("directory_target"):return directory_rows(page,people,domains,rows)
    if source_domain not in domains:return []
    title=fold(page["title"])
    path=urlsplit(page["url"]).path.lower()
    relevant=bool(re.search(r"contact|team|staff|people|agents|about|work.with.us|sales|partner|press|show|business|london|commissioning|commercials",path+" "+title))
    form_proof=[]
    out=[]
    for i,(n,text) in enumerate(rows):
        if FORM_INPUT.search(text): form_proof.append(n)
        if IGNORED_LINE.search(text):continue
        prev=" · ".join(z for _,z in rows[max(0,i-2):i+1])
        full=" ".join(z for _,z in rows[max(0,i-2):min(len(rows),i+4)])
        if PRIVATE_ROUTE.search(text) or PRIVACY_LOCAL.search(text):continue
        for e in EMAIL.finditer(text):
            email=e[0].lower()
            domain=reg(email.rsplit("@",1)[-1])
            local=email.split("@")[0]
            if domain in PERSONAL or domain not in domains:continue
            if GENERIC.fullmatch(local):
                kind=kind_for_inbox(email)
                if kind and (relevant or ROUTE_CUE.search(prev) or GENERIC.fullmatch(local)):
                    out.append(record(page,kind,email,n,scope="Published organisation or team route"))
            else:
                p,start=supporting_person(rows,i,people,email)
                if p and not ADMIN.match(local):
                    out.append(record(page,"Named work email",email,n,start,p,"Name and business email on the same source listing"))
        # A displayed UK landline on a dedicated company contact page is a company route.
        for match in PHONE.finditer(text):
            phone=uk_phone(match[0])
            if not phone or not (match[0].lstrip().startswith("+") or UK_CUE.search(full) or source_domain.endswith(".uk")):continue
            if "fax" in text.casefold():continue
            p,start=supporting_person(rows,i,people,phone,phone=True)
            if p and (DIRECT_CUE.search(text) or row_contains_name(text,p["full_name"])):
                out.append(record(page,"Direct business phone",phone,n,start,p,"Number explicitly linked to the named person"))
            elif (not phone.startswith("+447") and (ROUTE_CUE.search(prev) or relevant)
                  and not DIRECT_CUE.search(text)
                  and not any(row_contains_name(text, person["full_name"]) for person in people)):
                out.append(company_phone_record(page, rows, i, match, phone))
    out.extend(north_american_phone_routes(page, rows, people, source_domain, relevant))
    form_label = any(re.search(r"\b(?:business|enquiry|enquiries|contact|partnership) (?:enquiry )?form\b", t, re.I) for _, t in rows)
    if form_proof and (page.get("has_contact_form") or form_label) and relevant and FORM_ROLE.search(title+" "+path+" "+" ".join(z for _,z in rows[:25])) and not re.search(r"privacy|refund|customer.service|careers|consumer|complaints|becoming.a.client",path):
        out.append(record(page,"Business form",page["url"],form_proof[0],scope="Public business enquiry form; functionality untested"))
    return out

PRIVATE_ROUTE = re.compile(r"(?:^|\b)(?:job application|press kit photographer|sales inquiry owner example|date of birth|company reg(?:istration)? no\.|VAT registration|personal email|privacy policy|contact the data protection)",re.I)

def split_values(value):
    return {x.strip().lower() for x in value.split("|") if x.strip()}

def compact(text):
    return " | ".join(dict.fromkeys(text))

def baseline_values(lead,kind):
    if kind in {"Company inbox","Department inbox"}:return split_values(lead["baseline_company_email"])
    if kind=="Company phone":return split_values(lead["baseline_company_phone"])
    if kind=="Named work email":return split_values(lead["baseline_named_work_email"])
    if kind=="Direct business phone":return split_values(lead["baseline_direct_phone"])
    return set()

def run(leads,orgs,pages,checked_date,decisions):
    by_org=defaultdict(list)
    for lead in leads:by_org[lead["company_id"]].append(lead)
    organisations={q["company_id"]:q for q in orgs}
    present=defaultdict(set)
    scans=[]
    evidence={}
    for p in pages:
        cid=p["company_id"]
        if p["retrieved_lines"]:present[cid].add(p["url"])
        scans.append({k:p.get(k) for k in ("company_id","input_url","url","title","source_ref","retrieved_lines","total_lines","status")} | {"organisation":organisations[cid]["organisation"],"checked_on":checked_date})
        for v in collect(p,by_org[cid],organisations[cid]):
            k=cid,v["lead_id"],v["channel_type"],v["value"]
            v["organisation"]=organisations[cid]["organisation"]
            v["checked_on"]=checked_date
            v["review_state"]="Automated evidence match"
            prior=evidence.get(k)
            if prior is None or (prior["source_kind"]!="Official organisation website" and v["source_kind"]=="Official organisation website"):
                evidence[k]=v
    for decision in decisions:
        k=tuple(decision[c] for c in ("company_id","lead_id","channel_type","value"))
        if k not in evidence:raise ValueError("Manual check did not match the evidence keys")
        if decision["decision"]=="Reject":evidence[k]["review_state"]="Rejected in manual review"
        elif decision["decision"]=="Confirm":evidence[k]["review_state"]="Manually confirmed against public source"
        else:raise ValueError("Invalid review decision")
        evidence[k]["manual_review_note"]=decision["note"]
    company_routes=defaultdict(list)
    named_routes=defaultdict(list)
    findings=list(evidence.values())
    for f in findings:
        if f["review_state"].startswith("Rejected"):continue
        (named_routes if f["lead_id"] else company_routes)[f["lead_id"] or f["company_id"]].append(f)
    output=[]
    for lead in leads:
        pid,cid=lead["lead_id"],lead["company_id"]
        routes=company_routes[cid]+named_routes[pid]
        prior_phone=bool(lead["baseline_company_phone"])
        prior_email=bool(lead["baseline_company_email"])
        prior_named=bool(lead["baseline_named_work_email"])
        prior_direct=bool(lead["baseline_direct_phone"])
        types=defaultdict(list)
        new_types=set()
        for f in routes:
            kind=f["channel_type"]
            types[kind].append(f["value"])
            if f["value"].lower() not in baseline_values(lead,kind):new_types.add(kind)
        any_company=bool(types["Company inbox"] or types["Department inbox"] or types["Company phone"])
        output.append(dict(
            pilot_id=lead["pilot_id"],full_name=lead["full_name"],organisation=lead["organisation"],source_title=lead["source_title"],
            company_inbox=compact(types["Company inbox"]+types["Department inbox"]),company_phone=compact(types["Company phone"]),
            named_work_email=compact(types["Named work email"]),direct_business_phone=compact(types["Direct business phone"]),
            business_form=compact(types["Business form"]),source_coverage="Public text retrieved" if present[cid] else "Source text unavailable",
            new_details_vs_baseline=compact(sorted(new_types)),first_company_route=any_company and not(prior_phone or prior_email),
            first_named_email=bool(types["Named work email"]) and not prior_named,
            first_direct_phone=bool(types["Direct business phone"]) and not prior_direct,
            baseline_company_route=prior_phone or prior_email,baseline_named_email=prior_named,baseline_direct_phone=prior_direct,
            sources_read=len(present[cid]),uk_source_basis=lead["uk_source_basis"],
            source_relationship_status=lead["source_relationship_status"],website_as_supplied=lead["site"],
            source_record_ids=lead["source_record_ids"],lead_id=pid,company_id=cid,person_id=lead["person_id"],
        ))
    counts=Counter(q["channel_type"] for q in findings if not q["review_state"].startswith("Rejected"))
    summary=[
        ("Leads gaining at least one first qualifying route",sum(r["first_company_route"] or r["first_named_email"] or r["first_direct_phone"] for r in output),"Company route, named work email or direct business phone newly fills an empty baseline category"),
        ("Organisations with a public company route",len({r["company_id"] for r in output if r["company_inbox"] or r["company_phone"]}),"Company route counted once per organisation"),
        ("Sampled leads",len(output),"Named source records with UK company or location evidence"),
        ("Sampled organisations",len(by_org),"One or more named leads per organisation"),
        ("Organisations with readable public source text",sum(bool(present[k]) for k in by_org),"Public company pages and separately labelled directory fallback"),
        ("Distinct readable source URLs",len({u for ss in present.values() for u in ss}),"Deduplicated across organisations"),
        ("Leads with a public company route",sum(bool(r["company_inbox"] or r["company_phone"]) for r in output),"Company or department inbox or published UK office phone"),
        ("Leads gaining first company route",sum(r["first_company_route"] for r in output),"Neither qualifying company email nor company phone in the lead's baseline"),
        ("Leads with a public named work email",sum(bool(r["named_work_email"]) for r in output),"Name and work email publicly attributed on the same person listing"),
        ("Leads gaining first named work email",sum(r["first_named_email"] for r in output),"Named work email blank in baseline"),
        ("Leads with a public direct business phone",sum(bool(r["direct_business_phone"]) for r in output),"Explicit person-level evidence required"),
        ("Leads gaining first direct business phone",sum(r["first_direct_phone"] for r in output),"No person-specific published direct dial in baseline"),
        ("Leads with a public business form",sum(bool(r["business_form"]) for r in output),"Forms reported separately"),
        ("Unique accepted published values or routes",sum(counts.values()),"Deduplicated per company or per named lead"),
        ("Evidence rows reviewed manually",len(decisions),"Purposeful sample of matches and potential false positives"),
        ("Manual sample confirmed",sum(d["decision"]=="Confirm" for d in decisions),"Source classification matched the evidence"),
        ("Manual sample rejected",sum(d["decision"]=="Reject" for d in decisions),"Excluded from pilot route counts"),
    ]
    return {"lead_results":output,"source_evidence":findings,"page_log":scans,
        "pilot_summary":[dict(metric=a,rows=b,basis=c) for a,b,c in summary],
        "finding_counts":dict(counts)}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--sample",type=Path,required=True)
    parser.add_argument("--organisations",type=Path,required=True)
    parser.add_argument("--pages",type=Path,nargs="+",required=True)
    parser.add_argument("--review",type=Path)
    parser.add_argument("--date",type=date.fromisoformat,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    leads=json.loads(args.sample.read_text())
    orgs=json.loads(args.organisations.read_text())
    pages=[json.loads(line) for p in args.pages for line in p.read_text().splitlines() if line.strip()]
    reviews=json.loads(args.review.read_text()) if args.review else []
    report=run(leads,orgs,pages,args.date.isoformat(),reviews)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report["pilot_summary"],ensure_ascii=False,indent=2))

if __name__=="__main__":main()
