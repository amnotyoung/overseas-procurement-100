"""Re-fetch the reviewed publisher documents and the cited passages of mutable web pages."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from html.parser import HTMLParser
import subprocess
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

from publication import ROOT, REGISTER, read, reviewed_catalog


class PublisherPage(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.passages = set()
        self.rule_files = []
        self.skip = None
        self.feed(body.decode("utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip = tag
        if tag == "a":
            href = dict(attrs).get("href") or ""
            url = urlsplit(href)
            if url.path.endswith("/download/rulefiledown.json"):
                self.rule_files.extend(parse_qs(url.query).get("fileNo", []))

    def handle_endtag(self, tag):
        if tag == self.skip:
            self.skip = None

    def handle_data(self, text):
        if not self.skip:
            normalized = " ".join(unicodedata.normalize("NFKC", text).split())
            self.passages.add(hashlib.sha256(normalized.encode()).hexdigest())


def fetch(url):
    return subprocess.check_output(["curl", "--fail", "--silent", "--show-error", "--location",
                                    "--retry", "2", "--retry-all-errors", "--retry-delay", "1",
                                    "--connect-timeout", "8", "--max-time", "25", "--", url])


def verify_source(source, get=fetch):
    if source["kind"] == "edition":
        body = (ROOT / source["path"]).read_bytes()
    else:
        body = get(source["url"])
    if source.get("passageHashes"):
        if not set(source["passageHashes"]) <= PublisherPage(body).passages:
            raise ValueError("reviewed text is missing or changed on the publisher page")
    elif hashlib.sha256(body).hexdigest() != source["sha256"]:
        raise ValueError("the official document differs from the reviewed bytes")
    url = urlsplit(source["url"])
    if url.hostname == "www.alio.go.kr" and url.path == "/download/rulefiledown.json":
        listing = PublisherPage(get(source["statusUrl"]))
        if listing.rule_files[-1:] != parse_qs(url.query)["fileNo"]:
            raise ValueError("the current ALIO filing differs from the reviewed attachment")


def main(keys):
    sources = read(REGISTER / "sources.json")
    registered = {s["id"] for model in reviewed_catalog() for s in model["verification"]["sources"]}
    selected = sorted(set(keys) or registered)
    if set(selected) - registered:
        raise ValueError("unknown or unpublished source " + str(set(selected) - registered))
    failures = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {key: pool.submit(verify_source, sources[key]) for key in selected}
        for key, result in pending.items():
            try:
                result.result()
                print("OK", key)
            except (OSError, subprocess.SubprocessError, UnicodeError, ValueError) as exc:
                failures.append(key)
                print(f"RECHECK {key}: {exc}", file=sys.stderr)
    print(f"{len(selected) - len(failures)}/{len(selected)} publisher editions or passage sets verified")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
