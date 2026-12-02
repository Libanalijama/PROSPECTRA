"""Bounded, robots-aware retrieval of user-selected public company and directory pages."""
import argparse
from collections import deque
from contextlib import contextmanager
from html.parser import HTMLParser
import http.client
import fnmatch
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import demo_sources
from analyse_pilot import reg
from firecrawl_reader import PASSES_PER_SITE

AGENT = "PROSPECTRA/1.0"
RELEVANT = re.compile(r"(?:^|[/_-])(?:contact|enquir(?:e|ies)|get-in-touch|team|staff|people|agents|about|leadership|founders?|who-we-are|management|services|sales|partnerships?|press|commercial|commissioning)(?:[/_-]|$)", re.I)
EXCLUDE = re.compile(r"privacy|cookie|jobs|career|terms|complaints|log.?in|sign.?in|/(?:news|blog|project|work|portfolio)/", re.I)
BLOCKS = {"address","article","br","div","dd","dl","dt","footer","h1","h2","h3","h4","h5","header","li","main","p","section","tr","nav","textarea"}
CONTACT_CONTEXT_TAGS = {"address", "h1", "h2", "h3", "h4", "h5"}
OMIT = {"script","style","template","noscript","svg"}
USE_RESTRICTION = re.compile(
    r"\b(?:no (?:scraping|automated (?:collection|access))|(?:do not|must not|may not) "
    r"(?:scrape|harvest|(?:use|collect) (?:these |our |the )?(?:details|contact (?:information|details)) for "
    r"(?:marketing|commercial|solicitation))|not (?:to be used|for use) for (?:marketing|solicitation))\b", re.I)
LIMIT = 1_500_000
REDIRECTS = {301, 302, 303, 307, 308}
_ORIGIN_TIMES = {}
_RATE_LOCK = threading.Lock()


class BusinessPage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.chunks = []
        self.context_marks = {}
        self.contact_context = {}
        self.links = []
        self.skip = 0
        self.anchor = None
        self.profiles = []
        self.in_form = False
        self.form_fields = []
        self.has_contact_form = False
        self.site_name = ""

    def handle_starttag(self, tag, attrs):
        if tag in OMIT:
            self.skip += 1
        if self.skip:
            return
        a = dict(attrs)
        if tag == "meta" and a.get("property", "").casefold() == "og:site_name":
            self.site_name = " ".join((a.get("content") or "").split())[:100]
        if tag in BLOCKS:
            self.chunks.append("\n")
        if tag in CONTACT_CONTEXT_TAGS:
            self.context_marks[len(self.chunks)] = tag
        if tag == "a":
            href = (a.get("href") or "").strip()
            if href.lower().startswith(("mailto:", "tel:")):
                self.chunks.extend((" ", href.partition(":")[2].split("?")[0], " "))
            else:
                self.links.append(href)
            self.anchor = (href, [])
        if tag == "form":
            self.in_form = True
            self.form_fields = []
        if self.in_form and tag in {"input", "textarea", "button"}:
            kind = (a.get("type") or tag).lower()
            self.form_fields.append(kind)
            if tag == "button" and kind == "submit":
                self.chunks.append(" [Button: Submit] ")
            if tag == "input" and kind not in {"hidden", "submit", "button"}:
                self.chunks.append(" [Input: " + kind + "] ")

    def handle_endtag(self, tag):
        if tag in OMIT and self.skip:
            self.skip -= 1
        if self.skip:
            return
        if tag == "a" and self.anchor:
            href, labels = self.anchor
            if re.fullmatch(r"https://(?:[a-z]{2,3}\.)?linkedin\.com/in/[\w%.-]+/?(?:\?[^\s]*)?", href, re.I):
                self.profiles.append((href.split("?")[0], " ".join(" ".join(labels).split())))
            self.anchor = None
        if tag == "form" and self.in_form:
            self.has_contact_form |= "textarea" in self.form_fields
            self.in_form = False
        if tag in BLOCKS:
            self.chunks.append("\n")

    def handle_data(self, text):
        if not self.skip:
            self.chunks.append(re.sub(r"\s+", " ", text))
            if self.anchor:
                self.anchor[1].append(text)

    def result(self):
        out = [" ".join(line.split()) for line in "".join(self.chunks).splitlines()]
        if self.context_marks:
            numbered = {raw: i for i, raw in enumerate(j for j, text in enumerate(out) if text)}
            raw = 0
            for index, chunk in enumerate(self.chunks):
                if index in self.context_marks and raw in numbered:
                    self.contact_context[numbered[raw]] = self.context_marks[index]
                raw += chunk.count("\n")
        return [line for line in out if line], self.links


def canonical(url):
    p = urlsplit(url)
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/", p.query, ""))


def public_addresses(url, domains):
    p = urlsplit(url)
    if (p.scheme not in {"http", "https"} or not p.hostname or p.username is not None
            or p.password is not None or p.port not in {None, 80, 443}
            or reg(p.hostname) not in domains or len(url) > 2048):
        raise ValueError("Address is outside the selected public site")
    addresses = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80),
                                   type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("Only public website addresses are supported")
    return addresses


def throttle(origin, delay=1):
    if delay > 8:
        raise ValueError("Robots crawl interval exceeds the collection window")
    with _RATE_LOCK:
        now = time.monotonic()
        when = max(now, _ORIGIN_TIMES.get(origin, 0) + max(1, delay))
        if when - now > 12:
            raise ValueError("Site already has pending requests. Try again later.")
        _ORIGIN_TIMES[origin] = when
        if len(_ORIGIN_TIMES) > 100:
            for key in [k for k, t in _ORIGIN_TIMES.items() if t < now - 8]:
                _ORIGIN_TIMES.pop(key)
    time.sleep(max(0, when - now))


class Robots:
    """Apply matching groups and longest wildcard/path rules; retain crawl intervals."""
    def __init__(self, content):
        self.intervals = RobotFileParser()
        self.intervals.parse(content.splitlines())
        groups = []
        names, rules = [], []
        in_rules = False
        for line in content.splitlines():
            line = line.split("#", 1)[0].strip()
            key, sep, val = line.partition(":")
            if not sep:
                continue
            key, val = key.strip().lower(), val.strip()
            if key == "user-agent":
                if in_rules:
                    groups.append((names, rules))
                    names, rules, in_rules = [], [], False
                if val:
                    names.append(val.lower())
            elif names:
                in_rules = True
                if key in {"disallow", "allow"} and val:
                    rules.append((key, val))
        groups.append((names, rules))
        agent_name = AGENT.split("/", 1)[0].lower()
        exact = [group for names, group in groups if agent_name in names]
        self.patterns = [rule for group in (exact or [g for n, g in groups if "*" in n]) for rule in group]

    def permits(self, url):
        p = urlsplit(url)
        path = p.path + ("?" + p.query if p.query else "")
        longest = (-1, True)
        for action, value in self.patterns:
            end = value.endswith("$")
            value = value[:-1] if end else value
            # fnmatch's compiled glob handles successive wildcards without exponential backtracking.
            pattern = value.replace("[", "[[]").replace("?", "[?]")
            if fnmatch.fnmatchcase(path, pattern if end else pattern + "*"):
                longest = max(longest, (len(value.replace("*", "")), action == "allow"))
        return longest[1]

    def interval(self):
        rate = self.intervals.request_rate(AGENT)
        return max(self.intervals.crawl_delay(AGENT) or 0,
                   rate.seconds / rate.requests if rate and rate.requests else 0)


class Collector:
    def __init__(self):
        self.rules = {}

    @contextmanager
    def request(self, url, domains, delay=1, accept="text/html,text/plain"):
        addresses = public_addresses(url, domains)
        p = urlsplit(url)
        throttle(reg(p.hostname), delay)

        # Connect to the validated numeric address while retaining the original host
        # for TLS verification, SNI and the HTTP Host header.
        def connect_address(_address, timeout, source_address=None):
            last = None
            for family, kind, proto, _, sockaddr in addresses[:3]:
                stream = socket.socket(family, kind, proto)
                stream.settimeout(timeout)
                try:
                    stream.connect(sockaddr)
                    return stream
                except OSError as exc:
                    stream.close()
                    last = exc
            raise last or OSError("No reachable public address")

        connection_type = http.client.HTTPSConnection if p.scheme == "https" else http.client.HTTPConnection
        conn = connection_type(p.hostname, p.port, timeout=7)
        conn._create_connection = connect_address
        try:
            path = urlunsplit(("", "", p.path or "/", p.query, ""))
            conn.request("GET", path, headers={"User-Agent": AGENT, "Accept": accept, "Connection": "close"})
            response = conn.getresponse()
            try:
                yield response
            finally:
                response.close()
        finally:
            conn.close()

    def _read(self, url, domains, limit, robots=False, media_type="text/html"):
        for _ in range(4):
            delay = 1 if robots else self.permission(url, domains)
            with self.request(url, domains, delay, media_type if not robots else "text/plain") as response:
                status = response.status
                if status in REDIRECTS and response.headers.get("Location"):
                    new_url = canonical(urljoin(url, response.headers["Location"]))
                    if urlsplit(url).scheme == "https" and urlsplit(new_url).scheme != "https":
                        raise ValueError("Site redirected to an insecure address")
                    url = new_url
                    continue
                if status >= 300:
                    raise HTTPError(url, status, response.reason, response.headers, None)
                if not robots and response.headers.get_content_type() != media_type:
                    raise ValueError("Unexpected source format")
                if robots and response.headers.get_content_type() == "text/html":
                    raise ValueError("Robots file returned an HTML page")
                data = bytearray()
                deadline = time.monotonic() + 8
                while len(data) <= limit:
                    chunk = response.read1(min(65536, limit + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                    if time.monotonic() > deadline:
                        raise TimeoutError("Page read timed out")
                if len(data) > limit:
                    raise ValueError("Page exceeds size limit")
                return url, data.decode(response.headers.get_content_charset() or "utf-8", "replace")
        raise ValueError("Redirect limit reached")

    def permission(self, url, domains):
        p = urlsplit(url)
        root = urlunsplit((p.scheme, p.netloc, "/robots.txt", "", ""))
        if root not in self.rules:
            try:
                _, rules = self._read(root, domains, 512000, robots=True)
            except HTTPError as exc:
                if exc.code not in {404, 410}:
                    raise ValueError(f"Robots access unavailable (HTTP {exc.code})") from None
                rules = ""
            self.rules[root] = Robots(rules)
        policy = self.rules[root]
        if not policy.permits(url):
            raise ValueError("Blocked by robots.txt")
        return policy.interval()

    def json_document(self, url, domains):
        return self._read(url, domains, LIMIT, media_type="application/json")

    def document(self, url, domains):
        if demo_sources.is_fixture(url):
            content = demo_sources.document(url)
            if content is None:
                raise ValueError("Sample page unavailable")
            return url, content
        final_url, content = self._read(url, domains, LIMIT)
        chart_document(content)
        return final_url, content


def chart_document(html):
    chart = BusinessPage()
    chart.feed(html)
    lines, links = chart.result()
    # Hidden terms on other pages still need a researcher to review them.
    if any(USE_RESTRICTION.search(line) for line in lines):
        raise ValueError("Collection restricted by the published page")
    return chart, lines, links


def failure_message(exc):
    if isinstance(exc, HTTPError):
        return f"HTTP {exc.code} · page unavailable"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "Timed out contacting site"
    if isinstance(exc, ssl.SSLError):
        return "TLS certificate or connection error"
    if isinstance(exc, (socket.gaierror, ConnectionError)):
        return "Website connection unavailable"
    return str(exc)[:180] or "Page unavailable"


def page_result(item, returned, chart, lines, status):
    return dict(item, url=returned, title=" ".join(lines[:5])[:120] or "Public company page",
                retrieved_lines=len(lines), total_lines=len(lines), status=status,
                profiles=chart.profiles, has_contact_form=chart.has_contact_form, site_name=chart.site_name,
                contact_context=chart.contact_context,
                text="\n".join(f"L{i}: {line}" for i, line in enumerate(lines)))


def collect(orgs, max_pages, reader=None):
    collector = Collector()
    for org in orgs:
        start = canonical(org["site"])
        p = urlsplit(start)
        candidates = deque(dict.fromkeys([start, urlunsplit((p.scheme, p.netloc, "/", "", ""))]))
        seen = set()
        attempts = 0
        additional_reads = 0
        while candidates and attempts < max_pages:
            url = candidates.popleft()
            if url in seen:
                continue
            attempts += 1
            seen.add(url)
            item = dict(company_id=org["company_id"], url=url, input_url=url, title="", source_ref="")
            domains = set(org["domains"])
            try:
                returned, html = collector.document(url, domains)
                seen.add(returned)
                chart, lines, links = chart_document(html)
            except (ValueError, OSError, LookupError, http.client.HTTPException) as exc:
                yield dict(item, text="", retrieved_lines=0, total_lines=0, status=failure_message(exc))
                continue
            baseline = page_result(item, returned, chart, lines, "Read" if lines else "No readable text")
            extra_links = []
            companion = None
            if reader and additional_reads < PASSES_PER_SITE and not demo_sources.is_fixture(returned):
                additional_reads += 1
                try:
                    throttle(reg(urlsplit(returned).hostname), collector.permission(returned, domains))
                    rendered = reader.read(returned, AGENT)
                except (ValueError, OSError, LookupError, http.client.HTTPException) as exc:
                    companion = dict(item, url=returned, status=f"Firecrawl Local: {failure_message(exc)}", retrieved_lines=0)
                else:
                    try:
                        extra_chart, extra_lines, extra_links = chart_document(rendered)
                    except ValueError as exc:
                        yield dict(item, url=returned, status=failure_message(exc), retrieved_lines=0)
                        continue
                    companion = page_result(dict(item, reader="Firecrawl Local"), returned, extra_chart, extra_lines,
                                            "Read with Firecrawl Local" if extra_lines else "Firecrawl Local found no readable text")
            yield baseline
            if companion:
                yield companion
            for link in links + extra_links:
                try:
                    dest = canonical(urljoin(returned, link))
                    part = urlsplit(dest)
                    if (reg(part.hostname or "") in domains and RELEVANT.search(part.path)
                            and not EXCLUDE.search(part.path) and dest not in seen and dest not in candidates):
                        candidates.append(dest)
                except ValueError:
                    continue
            candidates = deque(sorted(candidates, key=page_priority))


def page_priority(url):
    path = urlsplit(url).path.casefold()
    if path == "/":
        return 0
    if re.search(r"contact|enquir|in-touch|team|people|leadership|founder|staff|management", path):
        return 1
    return 2 if path.rstrip("/") in {"/about", "/about-us", "/services"} else 3


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--max-pages", type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    with args.output.open("w", encoding="utf-8") as stream:
        args.output.chmod(0o600)
        for row in collect(json.loads(args.manifest.read_text()), args.max_pages):
            print(json.dumps(row, ensure_ascii=False), file=stream, flush=True)


if __name__ == "__main__":
    main()
