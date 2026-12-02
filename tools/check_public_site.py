"""Check the actual publishable tree, including orphan pages and offline iframe contents."""
from collections import defaultdict
from html import unescape
from html.parser import HTMLParser
import re
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

from publication import ROOT, reviewed_catalog, sync_public_data


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.steps = []
        self.links = []
        self.frames = []
        self.step_text = {}
        self.step_refs = defaultdict(list)
        self.current = None
        self.in_main = False
        self.main_text = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "main":
            self.in_main = True
        if tag == "li" and "data-reviewed-step" in attrs:
            self.current = attrs["data-reviewed-step"]
            self.steps.append(self.current)
            self.step_text[self.current] = []
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
            if self.current:
                self.step_refs[self.current].append(attrs["href"])
        if tag == "iframe":
            self.frames.append(attrs.get("srcdoc", ""))

    def handle_data(self, data):
        if self.in_main:
            self.main_text.append(data)
        if self.current:
            self.step_text[self.current].append(data)

    def handle_endtag(self, tag):
        if tag == "main":
            self.in_main = False
        if tag == "li":
            self.current = None


def exact(actual, expected, label):
    if sorted(actual) != sorted(expected):
        raise ValueError(f"{label}: unexpected {set(actual) - set(expected)}, missing {set(expected) - set(actual)} or duplicates")


def check_detail(html, model):
    page = Page(html)
    nodes = model["process"]["nodes"]
    if page.steps != [n["id"] for n in nodes]:
        raise ValueError(f'{model["slug"]}: missing, extra or reordered steps')
    if model["publication"]["scope"] not in unescape(html) or model["asOfDate"] not in html:
        raise ValueError(f'{model["slug"]}: review scope or date missing')
    expected_main = [model["name"], model["publication"]["scope"], model["publication"]["label"],
                     "· 대조일", model["asOfDate"], "원문을 확인한 항목",
                     "각 항목에 적용 주체와 근거 위치를 표시합니다. 항목의 배열은 법정 선후관계를 뜻하지 않습니다.",
                     "항목과 출처 복사"]
    for node in nodes:
        text = "".join(page.step_text[node["id"]])
        refs = node["legal_basis"]
        labels, urls = [], []
        for ref in refs:
            labels.append(f'{ref["publisher"]} · {ref["law"]} · {ref["edition"]} · {ref["article"]}')
            urls.append(ref["url"])
            if ref.get("archiveUrl"):
                labels.append("같은 원문 보관 사본")
                urls.append(ref["archiveUrl"])
        expected = node["name"] + node["actor"] + " · " + node["action"] + "근거 원문 · " + "".join(labels)
        expected_main.append(expected)
        if re.sub(r"\s+", "", text) != re.sub(r"\s+", "", expected):
            raise ValueError(f'{model["slug"]}/{node["id"]}: published wording differs')
        if page.step_refs[node["id"]] != urls:
            raise ValueError(f'{model["slug"]}/{node["id"]}: source links differ')
        if any(r["article"] not in text for r in node["legal_basis"]):
            raise ValueError(f'{model["slug"]}/{node["id"]}: missing locator')
    if re.sub(r"\s+", "", "".join(page.main_text)) != re.sub(r"\s+", "", "".join(expected_main)):
        raise ValueError(f'{model["slug"]}: unexpected public content outside the reviewed wording')
    return page


def check_site(models, site, dist):
    countries = defaultdict(list)
    expected = {"index.html", "verification/index.html", "errata/index.html", "construction/index.html"}
    catalog_links = Page((site / "index.html").read_text()).links
    model_paths = {f'model/{m["slug"]}/index.html' for m in models}
    exact([u for u in catalog_links if u.startswith("model/")], model_paths, "catalogue links")
    for m in models:
        countries[m["countryKey"]].append(m)
        name = f'model/{m["slug"]}/index.html'
        expected.add(name)
        check_detail((site / name).read_text(), m)
    for key, subset in countries.items():
        if any(m["axis"] == "construction" for m in subset):
            expected.update({f"construction/{key}/index.html", f"model/{key}-construction-regulations/index.html"})
        frames = Page((dist / (key + ".html")).read_text()).frames
        ordered = sorted(subset, key=lambda m: m["priority"])
        if len(frames) != len(ordered):
            raise ValueError(f"{key}: offline model set differs")
        for frame, model in zip(frames, ordered):
            check_detail(frame, model)
    exact([p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()], expected, "published files")
    exact([p.name for p in dist.iterdir()], [key + ".html" for key in countries], "offline downloads")
    for relative in expected:
        p = site / relative
        for url in Page(p.read_text()).links:
            parts = urlsplit(url)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            target = (p.parent / unquote(parts.path)).resolve()
            if site.resolve() not in target.parents or not target.exists():
                raise ValueError(f"{relative}: missing or external local link {url}")


def main():
    models = reviewed_catalog()
    sync_public_data(models, check=True)
    check_site(models, ROOT / "site", ROOT / "dist")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        from publication import identities
        steps = sum(len(m["process"]["nodes"]) for m in models)
        withheld = len(identities()) - len(models)
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            summary.write(f"## 공개 범위 검증\n\n공개 {len(models)}개 모델 및 {steps}개 항목, 미등재 {withheld}개 모델. "
                          "공개 목록·상세·호환 주소·원문 위치·오프라인 파일을 대조했습니다.\n")
    print(f"공개 상세·목록·원문·오프라인 파일과 전체 경로 통과 ({len(models)}개 모델)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
