"""Check the actual publishable tree, including orphan pages and offline iframe contents."""
from collections import defaultdict
from html import unescape
from html.parser import HTMLParser
import base64
import re
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from publication import ROOT, reviewed_catalog, sync_public_data
from reviewed_diagram import svg_diagram


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.steps = []
        self.links = []
        self.frames = []
        self.downloads = []
        self.step_text = {}
        self.step_refs = defaultdict(list)
        self.transitions = []
        self.edge_refs = defaultdict(list)
        self.transition = None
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
        if tag == "li" and "data-reviewed-transition" in attrs:
            self.transition = attrs["data-reviewed-transition"]
            self.transitions.append(self.transition)
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
            if attrs.get("download"):
                self.downloads.append((attrs["download"], attrs["href"]))
            if self.current:
                self.step_refs[self.current].append(attrs["href"])
            if self.transition:
                self.edge_refs[self.transition].append(attrs["href"])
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
            self.transition = None


def exact(actual, expected, label):
    if sorted(actual) != sorted(expected):
        raise ValueError(f"{label}: unexpected {set(actual) - set(expected)}, missing {set(expected) - set(actual)} or duplicates")


def compact(value):
    return "".join(value.split())


def check_diagram(xml, model, *, narrow=False):
    root = ET.fromstring(xml)
    ns = "{http://www.w3.org/2000/svg}"
    layout = "narrow" if narrow else "wide"
    uid = model["slug"] + "-" + layout
    if root.tag != ns + "svg" or root.get("data-reviewed-diagram") != model["slug"] or root.get("data-layout") != layout:
        raise ValueError(f'{model["slug"]}: invalid diagram identity')
    nodes = {n["id"]: n for n in model["process"]["nodes"]}
    edges = {e["id"]: e for e in model["process"]["edges"]}
    cards = root.findall(f'.//{ns}a[@data-diagram-node]')
    arrows = root.findall(f'.//{ns}a[@data-diagram-edge]')
    routes = {a.get("data-diagram-route"): a for a in root.findall(f'.//{ns}a[@data-diagram-route]')}
    jumps = {a.get("data-diagram-jump"): a for a in root.findall(f'.//{ns}a[@data-diagram-jump]')}
    exact([c.get("data-diagram-node") for c in cards], nodes, "diagram cards")
    exact([a.get("data-diagram-edge") for a in arrows], edges, "diagram transitions")
    exact(routes, edges, "diagram routes")
    exact(jumps, edges, "diagram destinations")
    def visible(parent, style):
        field = parent.find(f'{ns}text[@class="{style}"]')
        return compact("".join(field.itertext())) if field is not None else None
    overviews = {n["id"]: [f for f in n["facts"] if f.get("overview")] for n in nodes.values()}
    overviews = {key: fields for key, fields in overviews.items() if fields}
    if len(overviews) < 2:
        overviews = {}
    summaries = root.findall(f'.//{ns}a[@data-diagram-summary]')
    exact([s.get("data-diagram-summary") for s in summaries], overviews, "diagram overview")
    period_labels = {"시기", "착수 연도"}
    schedule = bool(overviews) and all(any(f["label"] in period_labels for f in fields) for fields in overviews.values())
    overview_edges = [edge["id"] for one, two in zip(overviews, list(overviews)[1:]) for edge in edges.values()
                      if schedule and (edge["source"], edge["target"]) == (one, two)]
    exact([p.get("data-summary-edge") for p in root.findall(".//*[@data-summary-edge]")], overview_edges,
          "timeline arrows between reviewed neighbors")
    for s in summaries:
        key = s.get("data-diagram-summary")
        if visible(s, "rb-name") != compact(nodes[key]["name"]) or s.get("href") != "#" + uid + "-" + key:
            raise ValueError(f'{model["slug"]}: incorrect overview destination')
        displayed = [(g.get("data-overview-fact"), visible(g, "rb-label"), visible(g, "rb-actor") or visible(g, "rb-value"))
                     for g in s.findall(f'{ns}g[@data-overview-fact]')]
        fields = sorted(overviews[key], key=lambda f: f["label"] not in period_labels) if schedule else overviews[key]
        if displayed != [(f["label"], None if schedule else compact(f["label"]), compact(f["value"])) for f in fields]:
            raise ValueError(f'{model["slug"]}/{key}: incorrect overview facts')
    bounds = {}
    for card in cards:
        node = nodes[card.get("data-diagram-node")]
        labels = {t.get("class"): compact("".join(t.itertext())) for t in card.findall(ns + "text")}
        expected = {"rb-name": compact(node["name"]),
                    "rb-cite": compact(" · ".join(r["article"] for r in node["legal_basis"]))}
        actor = card.find(f'{ns}g[@data-actor-step="{node["id"]}"]')
        if actor is None or actor.get("data-diagram-actor") != node["actor"] or visible(actor, "rb-actor") != compact(node["actor"]):
            raise ValueError(f'{model["slug"]}/{node["id"]}: incorrect visible actor')
        fields = card.findall(f'{ns}g[@data-diagram-fact="{node["id"]}"]')
        if [(visible(g, "rb-label"), visible(g, "rb-value")) for g in fields] != [
                (compact(f["label"]), compact(f["value"])) for f in node["facts"]]:
            raise ValueError(f'{model["slug"]}/{node["id"]}: missing or altered visible decision facts')
        ref = node["legal_basis"][0]
        if labels != expected or card.get("id") != uid + "-" + node["id"] or card.get("href") != (ref.get("archiveUrl") or ref["url"]):
            raise ValueError(f'{model["slug"]}/{node["id"]}: incorrect diagram label or evidence')
        rect = card.find(ns + "rect")
        bounds[node["id"]] = (float(rect.get("x")) + float(rect.get("width")), float(rect.get("y")), float(rect.get("height")))
    if len(root.findall(".//*[@marker-end]")) != len(edges) + len(overview_edges):
        raise ValueError(f'{model["slug"]}: arrow without a reviewed transition')
    for arrow in arrows:
        edge = edges[arrow.get("data-diagram-edge")]
        start, end = edge["source"], edge["target"]
        ref = edge["legal_basis"][0]
        if (arrow.get("data-source"), arrow.get("data-target"), arrow.get("href")) != (start, end, ref.get("archiveUrl") or ref["url"]):
            raise ValueError(f'{model["slug"]}: transition endpoints or citation differ')
        if visible(arrow, "rb-condition") != compact(edge["label"]):
            raise ValueError(f'{model["slug"]}: incorrect visible transition condition')
        jump = jumps[edge["id"]]
        if jump.get("href") != "#" + uid + "-" + end or visible(jump, "rb-destination") != compact("→ " + nodes[end]["name"]):
            raise ValueError(f'{model["slug"]}: incorrect visible transition destination')
        route = routes[edge["id"]]
        hit = arrow.find(ns + "rect")
        if route.get("href") != arrow.get("href") or hit is None or float(hit.get("height")) < 24:
            raise ValueError(f'{model["slug"]}: invalid transition click target')
        path = route.find(f'{ns}path[@marker-end]')
        wide_path = route.find(f'{ns}path[@class="rb-flow-hit"]')
        if path is None or wide_path is None or wide_path.get("d") != path.get("d"):
            raise ValueError(f'{model["slug"]}: invalid clickable route')
        match = re.fullmatch(r"M(\d+) (\d+) H(\d+) V(\d+) H(\d+)", path.get("d"))
        if not match or path.get("marker-end") != f'url(#flow-{uid})':
            raise ValueError(f'{model["slug"]}: missing directed route')
        x1, y1, rail, y2, x2 = map(int, match.groups())
        right1, top1, h1 = bounds[start]
        right2, top2, h2 = bounds[end]
        if not (right1 <= x1 <= right1+3 and right2 <= x2 <= right2+3 and rail > max(x1,x2)
                and top1 < y1 < top1+h1 and top2 < y2 < top2+h2):
            raise ValueError(f'{model["slug"]}: arrow is not attached to the reviewed source and target cards')


def check_detail(html, model, *, standalone=False):
    diagrams = re.findall(r"<svg\b.*?</svg>", html, re.S)
    if diagrams != [svg_diagram(model), svg_diagram(model, narrow=True)]:
        raise ValueError(f'{model["slug"]}: missing or changed inline diagram')
    check_diagram(diagrams[0], model)
    check_diagram(diagrams[1], model, narrow=True)
    page = Page(html.replace(diagrams[0], "", 1).replace(diagrams[1], "", 1))
    asset = model["slug"] + ".svg"
    download = ("data:image/svg+xml;base64," + base64.b64encode((diagrams[0] + "\n").encode()).decode()
                if standalone else "../../boards/" + asset)
    if page.downloads != [(asset, download)]:
        raise ValueError(f'{model["slug"]}: incorrect diagram download')
    nodes = model["process"]["nodes"]
    if page.steps != [n["id"] for n in nodes]:
        raise ValueError(f'{model["slug"]}: missing, extra or reordered steps')
    if model["publication"]["scope"] not in unescape(html) or model["asOfDate"] not in html:
        raise ValueError(f'{model["slug"]}: review scope or date missing')
    expected_main = [model["name"], model["publication"]["scope"], model["publication"]["label"],
                     "· 대조일", model["asOfDate"], "업무구조도", "SVG 저장"]
    if len(nodes) >= 3:
        expected_main.extend(["항목 바로가기", "항목 선택", *(node["name"] for node in nodes)])
    edges = model["process"]["edges"]
    if page.transitions != [edge["id"] for edge in edges]:
        raise ValueError(f'{model["slug"]}: transition evidence list differs')
    expected_main.append("조건을 선택하면 연결 근거가 열립니다. 화살표 옆 단계 이름을 선택하면 그 단계로 이동합니다."
                         if edges else "항목을 선택하면 전체 설명과 원문 근거가 열립니다.")
    if edges:
        names = {n["id"]: n["name"] for n in nodes}
        expected_main.append(f"연결 근거 {len(edges)}건")
        for edge in edges:
            ref = edge["legal_basis"][0]
            label = f'{ref["publisher"]} · {ref["law"]} · {ref["edition"]} · {ref["article"]}'
            urls = [ref["url"]]
            if ref.get("archiveUrl"):
                label += " · 같은 원문 보관 사본"
                urls.append(ref["archiveUrl"])
            if page.edge_refs[edge["id"]] != urls:
                raise ValueError(f'{model["slug"]}: incorrect source URL for transition {edge["id"]}')
            expected_main.extend([names[edge["source"]] + " → " + names[edge["target"]], edge["label"], label,
                                  " · 연결 대조 " + edge["checkedOn"]])
    expected_main.extend(["원문을 확인한 항목", "각 항목에 적용 주체와 근거 위치를 표시합니다. 항목의 배열은 법정 선후관계를 뜻하지 않습니다.",
                          "항목과 출처 복사"])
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
    exact([u for u in catalog_links if u.startswith("model/")], model_paths | {p + "#workflow" for p in model_paths},
          "catalogue detail and diagram links")
    for m in models:
        countries[m["countryKey"]].append(m)
        name = f'model/{m["slug"]}/index.html'
        expected.add(name)
        check_detail((site / name).read_text(), m)
        asset = f'boards/{m["slug"]}.svg'
        expected.add(asset)
        stored = (site / asset).read_text(encoding="utf-8")
        if stored != svg_diagram(m) + "\n":
            raise ValueError(f"{asset}: downloadable diagram differs")
    for key, subset in countries.items():
        if any(m["axis"] == "construction" for m in subset):
            expected.update({f"construction/{key}/index.html", f"model/{key}-construction-regulations/index.html"})
        frames = Page((dist / (key + ".html")).read_text()).frames
        ordered = sorted(subset, key=lambda m: m["priority"])
        if len(frames) != len(ordered):
            raise ValueError(f"{key}: offline model set differs")
        for frame, model in zip(frames, ordered):
            check_detail(frame, model, standalone=True)
    exact([p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()], expected, "published files")
    exact([p.name for p in dist.iterdir()], [key + ".html" for key in countries], "offline downloads")
    for relative in expected:
        if relative.endswith(".svg"):
            continue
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
    steps = sum(len(m["process"]["nodes"]) for m in models)
    arrows = sum(len(m["process"]["edges"]) for m in models)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        from publication import identities
        withheld = len(identities()) - len(models)
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            summary.write(f"## 공개 범위 검증\n\n공개 {len(models)}개 모델 및 {steps}개 항목, 미등재 {withheld}개 모델. "
                          f"상세·오프라인·다운로드 업무구조도 {len(models)}개와 원문에서 확인한 연결 {arrows}개를 대조했습니다.\n")
    print(f"공개 경로·본문·오프라인 및 SVG 검사 통과 — 구조도 {len(models)}개, 단계 {steps}개, 화살표 {arrows}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
