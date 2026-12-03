"""Check the actual publishable tree, including orphan pages and offline iframe contents."""
from collections import defaultdict
from html import unescape
from html.parser import HTMLParser
import base64
import json
import re
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from publication import ROOT, reviewed_catalog, sync_public_data
from reviewed_diagram import studio_diagrams, svg_diagram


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
        self.grid = None
        self.grid_builder = None
        self.grid_depth = 0
        self.images = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "div" and attrs.get("id") == "board":
            if self.grid is not None or self.grid_builder is not None:
                raise ValueError("duplicated workflow board")
            self.grid_builder = ET.TreeBuilder()
        if self.grid_builder is not None:
            self.grid_builder.start(tag, attrs)
            self.grid_depth += 1
        if tag == "img":
            self.images.append((attrs.get("alt"), attrs.get("src")))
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
        if self.grid_builder is not None:
            self.grid_builder.data(data)
        elif self.in_main:
            self.main_text.append(data)
        if self.current:
            self.step_text[self.current].append(data)

    def handle_endtag(self, tag):
        if self.grid_builder is not None:
            self.grid_builder.end(tag)
            self.grid_depth -= 1
            if not self.grid_depth:
                self.grid = self.grid_builder.close()
                self.grid_builder = None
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


def check_diagram(xml, model):
    root = ET.fromstring(xml)
    ns = "{http://www.w3.org/2000/svg}"
    if root.tag != ns + "svg" or root.get("viewBox") != "0 0 1800 2400":
        raise ValueError(f'{model["slug"]}: missing Korea 100 Studio portrait')
    nodes = model["process"]["nodes"]
    blocks = root.findall(f'{ns}g[@filter="url(#card-shadow)"]')
    ids = [g.find(ns + "text").text for g in blocks]
    exact(ids, [n["id"] for n in nodes], "portrait steps")
    paths = [el for el in root.findall(ns + "path") if el.get("marker-end")]
    if len(paths) != len(model["process"]["edges"]):
        raise ValueError(f'{model["slug"]}: portrait transition count differs')
    labels = {el.text for el in root.findall(ns + "text")}
    if not {"단계 ↓", "행위자 묶음 →", model["name"]} <= labels:
        raise ValueError(f'{model["slug"]}: wrong portrait profile or title')


def element_text(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def check_grid(root, model):
    p = model["process"]
    if root is None or root.get("data-view") != "features" or root.find('svg[@id="edges"]') is None:
        raise ValueError(f'{model["slug"]}: missing interactive feature map')
    rows = root.findall("div")
    headers = rows[0].findall("div")[1:]
    if [el.get("data-feature") for el in headers] != p["stages"]:
        raise ValueError(f'{model["slug"]}: feature headings differ')
    axis = "행위주체 \\ 절차 구간" if model["axis"] == "construction" else "레인 \\ 게이트"
    expected_text = [axis]
    connected = {edge[k] for edge in p["edges"] for k in ("source", "target")}
    positions = {}
    mobile = small = 1
    for column, stage in enumerate(p["stages"], 1):
        members = [n for n in p["nodes"] if n["stage"] == stage]
        for index, member in enumerate(members):
            positions[member["id"]] = f"--col:{column};--rank:{index+2};--mobile-row:{mobile}"
            if len(p["nodes"]) >= 6:
                positions[member["id"]] += f";--small-col:{2+index%2};--small-row:{small+index//2};--small-span:{2 if len(members)==1 else 1}"
            mobile += 1
        small += (len(members) + 1) // 2
    for el, stage in zip(headers, p["stages"]):
        contextual = connected and not any(n["id"] in connected for n in p["nodes"] if n["stage"] == stage)
        heading = ("관련 기능" if contextual and not re.match(r"^[A-Z]\d+ ", stage) else "") + stage
        expected_text.append(heading)
        if compact(element_text(el)) != compact(heading):
            raise ValueError(f'{model["slug"]}: feature heading text differs')
    if len(rows) != len(p["lanes"]) + 1:
        raise ValueError(f'{model["slug"]}: actor row count differs')
    for row, actor in zip(rows[1:], p["lanes"]):
        expected_text.append(actor)
        cells = row.findall("div")
        if element_text(cells[0]) != actor or len(cells) != len(headers) + 1:
            raise ValueError(f'{model["slug"]}: actor or stage grid differs')
        for cell, stage in zip(cells[1:], p["stages"]):
            if (cell.get("data-lane"), cell.get("data-stage")) != (actor, stage):
                raise ValueError(f'{model["slug"]}: incorrect actor/feature assignment')
            nodes = [n for n in p["nodes"] if n["stage"] == stage and n["lane"] == actor]
            buttons = cell.findall("button")
            if [b.get("data-id") for b in buttons] != [n["id"] for n in nodes]:
                raise ValueError(f'{model["slug"]}: unexpected steps in feature cell')
            for button, node in zip(buttons, nodes):
                tag = {"key": "핵심", "bottleneck": "유의", "loop": "회귀"}.get(node["emphasis"], "")
                facts = {f["label"]: f["value"] for f in node["facts"]}
                signals = "".join(k + facts[k] for k in node["signals"]) + "".join(k + "→" + facts[k] for k in node["outcomes"])
                expected = node["id"] + tag + node["name"] + node["purpose"] + signals + actor
                expected_text.append(expected)
                if button.get("style") != positions[node["id"]]:
                    raise ValueError(f'{model["slug"]}/{node["id"]}: wrong desktop or mobile feature position')
                if button.get("data-feature") != stage or compact(element_text(button)) != compact(expected):
                    raise ValueError(f'{model["slug"]}/{node["id"]}: incorrect visible node role or decision facts')
                role = element_text(button.find('span[@class="node-purpose"]'))
                name = element_text(button.find('span[@class="nm"]'))
                if role != node["purpose"] or name != node["name"]:
                    raise ValueError(f'{model["slug"]}/{node["id"]}: missing visible node role')
    if compact(element_text(root)) != compact("".join(expected_text)):
        raise ValueError(f'{model["slug"]}: unexpected wording in workflow board')


def check_detail(html, model, *, standalone=False, studio_svg=None):
    page = Page(html)
    check_grid(page.grid, model)
    p = model["process"]
    serialized = re.findall(r"(?:<script>|\n)var EDGES=([^\n]+);\n", html)
    expected_edges = [{k: edge[k] for k in ("id", "source", "target", "type", "label")} for edge in p["edges"]]
    if len(serialized) != 1 or json.loads(serialized[0]) != expected_edges:
        raise ValueError(f'{model["slug"]}: incorrect interactive transition endpoints or conditions')
    asset = model["slug"] + ".svg"
    download = "../../boards/" + asset
    if standalone:
        svg = studio_svg if studio_svg is not None else svg_diagram(model)
        download = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode("ascii")
    if page.downloads != [(asset, download)] or page.images != [(model["name"] + " 행위주체별 세로판", download)]:
        raise ValueError(f'{model["slug"]}: incorrect portrait preview or download')
    nodes = model["process"]["nodes"]
    if page.steps != [n["id"] for n in nodes]:
        raise ValueError(f'{model["slug"]}: missing, extra or reordered steps')
    if model["publication"]["scope"] not in unescape(html) or model["asOfDate"] not in html:
        raise ValueError(f'{model["slug"]}: review scope or date missing')
    expected_main = [model["name"], model["publication"]["scope"], model["publication"]["label"],
                     "· 대조일", model["asOfDate"], model["name"] + " 업무구조도", p["purpose"], "기능별 흐름", "담당 주체별"]
    if len(nodes) >= 3:
        expected_main.extend(["항목 바로가기", "항목 선택", *(node["name"] for node in nodes)])
    edges = model["process"]["edges"]
    if page.transitions != [edge["id"] for edge in edges]:
        raise ValueError(f'{model["slug"]}: transition evidence list differs')
    if edges:
        expected_main.append("연결 조건 모두 보기")
    if len(nodes) >= 6:
        expected_main.append("노드 설명 펼치기")
    expected_main.append("← 좌우로 넘겨 전체 절차 보기 →")
    expected_main.append("화살표는 원문에서 확인한 연결입니다. 노드를 선택하면 앞뒤 업무와 전달 조건을 볼 수 있습니다."
                         if edges else "원문에서 확인된 기능을 표시합니다. 노드를 선택하면 담당 업무와 근거를 볼 수 있습니다.")
    expected_main.extend(["전체 흐름으로", "원문 근거 보기"])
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
    expected_main.extend(["세로판 보기 · Korea 100 Studio", "SVG 저장", "원문을 확인한 항목", "각 항목에 적용 주체와 근거 위치를 표시합니다. 항목의 배열은 법정 선후관계를 뜻하지 않습니다.",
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
        fields = "".join(f["label"] + f["value"] for f in node["facts"])
        expected = node["name"] + node["actor"] + " · " + node["action"] + fields + "근거 원문 · " + "".join(labels)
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
    portraits = studio_diagrams(models)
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
        check_diagram(stored, m)
        if stored != portraits[m["slug"]]:
            raise ValueError(f"{asset}: downloadable diagram differs")
    for key, subset in countries.items():
        if any(m["axis"] == "construction" for m in subset):
            expected.update({f"construction/{key}/index.html", f"model/{key}-construction-regulations/index.html"})
        frames = Page((dist / (key + ".html")).read_text()).frames
        ordered = sorted(subset, key=lambda m: m["priority"])
        if len(frames) != len(ordered):
            raise ValueError(f"{key}: offline model set differs")
        for frame, model in zip(frames, ordered):
            check_detail(frame, model, standalone=True, studio_svg=portraits[model["slug"]])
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
