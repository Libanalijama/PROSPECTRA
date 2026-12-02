"""Optional reader for the separately installed Firecrawl Local executable."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

MAX_RESPONSE_BYTES = 8_000_000
PAGE_TIMEOUT_MS = 8_000
PASSES_PER_SITE = 3


class ReaderError(ValueError):
    """A supplemental read failed. The native collector's results still apply."""


def executable():
    configured = os.environ.get("PROSPECTRA_FIRECRAWL_BIN")
    if configured:
        choices = [Path(configured).expanduser()]
    else:
        choices = [
            Path.home() / "Library/Application Support/PROSPECTRA/Tools/firecrawl-local",
            Path.home() / ".cargo/bin/firecrawl-local",
            Path("/opt/homebrew/bin/firecrawl-local"),
        ]
        if found := shutil.which("firecrawl-local"):
            choices.append(Path(found))
    for path in choices:
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            return path
    return None


def page_identity(value):
    parsed = urlsplit(value)
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), parsed.path or "/", parsed.query


def run_json(command, env, timeout):
    with tempfile.TemporaryFile() as output:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=output,
                                stderr=subprocess.DEVNULL, env=env, timeout=timeout, check=False)
        output.seek(0)
        raw = output.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ReaderError("response exceeded the size limit")
    if result.returncode:
        return result.returncode, {}
    return result.returncode, json.loads(raw)


class FirecrawlReader:
    def __init__(self, binary):
        self.binary = binary

    def read(self, url, user_agent):
        # Only the URL and public crawl policy are shared with the subprocess.
        # Do not inherit API credentials, HTTP proxies or Firecrawl settings.
        env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG", "SSL_CERT_FILE") if k in os.environ}
        env["FIRECRAWL_CLOUD"] = "off"
        command = [
            str(self.binary), "--browser", "auto", "scrape", "--public-only",
            "--format", "rawHtml", "--full-page", "--timeout", str(PAGE_TIMEOUT_MS),
            "--user-agent", user_agent, "--", url,
        ]
        try:
            code, reply = run_json(command, env, 13)
            if code or reply.get("success") is not True:
                raise ReaderError("page unavailable")
            page = reply["data"]
            meta = page["metadata"]
            if (page.get("source") == "firecrawl-cloud" or meta.get("source") == "firecrawl-cloud"
                    or page.get("blocked") or not 200 <= meta["statusCode"] < 300):
                raise ReaderError("page unavailable locally")
            if page_identity(meta["url"]) != page_identity(url):
                raise ReaderError("the page redirected outside the verified URL")
            html = page["rawHtml"]
            if not isinstance(html, str) or not html:
                raise ReaderError("no HTML returned")
            return html
        except subprocess.TimeoutExpired:
            raise ReaderError("timed out") from None
        except ReaderError:
            raise
        except (AttributeError, OSError, UnicodeError, KeyError, TypeError, ValueError):
            raise ReaderError("reader unavailable or returned an unreadable result") from None
