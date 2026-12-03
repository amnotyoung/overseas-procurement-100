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
        self.text_blocks = []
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
            if normalized:
                self.text_blocks.append(normalized.casefold())


def fetch(url):
    return subprocess.check_output(["curl", "--fail", "--silent", "--show-error", "--location",
                                    "--retry", "2", "--retry-all-errors", "--retry-delay", "1",
                                    "--connect-timeout", "8", "--max-time", "25", "--", url])


def verify_source(source, get=fetch):
    original = None
    if source.get("snapshot"):
        original = (ROOT / source["snapshot"]).read_bytes()
        if hashlib.sha256(original).hexdigest() != source["sha256"]:
            raise ValueError("archived official PDF differs from its reviewed fingerprint")
    result = "publisher"
    if source["kind"] == "edition":
        body = (ROOT / source["path"]).read_bytes()
        result = "original local edition"
    else:
        try:
            body = get(source["url"])
        except subprocess.CalledProcessError:
            if original is None or not source.get("statusProof"):
                raise
            # A transport denial is not a legal change. An immutable copy can
            # stand in only with identical bytes AND a live official status record.
            body = get(source["snapshotUrl"])
            result = "archived original + live official status (publisher download unavailable)"
    if source.get("passageHashes"):
        if not set(source["passageHashes"]) <= PublisherPage(body).passages:
            raise ValueError("reviewed text is missing or changed on the publisher page")
    elif hashlib.sha256(body).hexdigest() != source["sha256"]:
        raise ValueError("the official document differs from the reviewed bytes")
    if source.get("statusProof"):
        verify_status(source["statusProof"], get)
    url = urlsplit(source["url"])
    if url.hostname == "www.alio.go.kr" and url.path == "/download/rulefiledown.json":
        listing = PublisherPage(get(source["statusUrl"]))
        if listing.rule_files[-1:] != parse_qs(url.query)["fileNo"]:
            raise ValueError("the current ALIO filing differs from the reviewed attachment")
    return result


def verify_status(proofs, get):
    for proof in proofs:
        try:
            blocks = PublisherPage(get(proof["url"])).text_blocks
        except (subprocess.CalledProcessError, UnicodeError):
            continue
        if not any(proof["title"].casefold() in part for part in blocks):
            continue
        field = proof["field"].casefold()
        values = [v for k, v in zip(blocks, blocks[1:]) if k == field]
        if values:
            if set(values) != {proof["value"].casefold()}:
                raise ValueError("the publisher register no longer confirms the reviewed status")
            return
    raise ValueError("no accessible official register confirms the document's status")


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
                method = result.result()
                print("OK", key, "·", method)
            except (OSError, subprocess.SubprocessError, UnicodeError, ValueError) as exc:
                failures.append(key)
                print(f"RECHECK {key}: {exc}", file=sys.stderr)
    print(f"{len(selected) - len(failures)}/{len(selected)} publisher editions or passage sets verified")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
