"""Draw the reviewed actor–step map as one self-contained, accessible SVG."""
from collections import defaultdict
import unicodedata
from xml.etree import ElementTree as ET


def element(parent, tag, **attributes):
    return ET.SubElement(parent, tag, {key.replace("_", "-"): str(value) for key, value in attributes.items()})


def lines(text, limit):
    """Wrap Korean and Latin text using display-cell widths, retaining every character."""
    result, line, used = [], "", 0
    for word in text.split():
        widths = [2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in word]
        if line and used + 1 + sum(widths) > limit:
            result.append(line)
            line, used = "", 0
        if line:
            line += " "
            used += 1
        for char, width in zip(word, widths):
            if line and used + width > limit:
                result.append(line)
                line, used = "", 0
            line += char
            used += width
    return result + ([line] if line else [])


def write_text(parent, x, y, style, content, leading=16):
    text = element(parent, "text", x=x, y=y)
    text.set("class", style)
    for index, line in enumerate(content):
        element(text, "tspan", x=x, dy=leading if index else 0).text = line


def ordered_nodes(nodes, edges):
    """Keep connected components together. Never synthesize a transition to order cards."""
    by_id = {n["id"]: n for n in nodes}
    neighbors, predecessors = defaultdict(set), defaultdict(set)
    for e in edges:
        a, b = e["source"], e["target"]
        neighbors[a].add(b)
        neighbors[b].add(a)
        predecessors[b].add(a)
    result, visited = [], set()
    for first in by_id:
        if first in visited:
            continue
        group, stack = set(), [first]
        while stack:
            key = stack.pop()
            if key not in group:
                group.add(key)
                stack.extend(neighbors[key] - group)
        visited.update(group)
        pending = [key for key in by_id if key in group]
        while pending:
            # A documented return loop may have no unblocked first node.
            key = next((k for k in pending if not predecessors[k].intersection(pending)), pending[0])
            pending.remove(key)
            result.append(by_id[key])
    return result


STYLE = """
.rb-bg{fill:var(--bg,#fff)}.rb-rule{stroke:var(--line,#dce4df)}
.rb-head,.rb-id,.rb-cite,.rb-foot{fill:var(--muted,#53665a)}
.rb-head{font-size:12px;font-weight:700}.rb-id{font-size:11px;font-weight:700;letter-spacing:.06em}
.rb-actor{fill:var(--key-bg,#eaf5ee);stroke:var(--key,#20834a);stroke-opacity:.4}
.rb-actor-name{fill:var(--fg,#18271d);font-size:15px;font-weight:600}
.rb-card{fill:var(--bg,#fff);stroke:var(--muted,#738579);stroke-width:1.2}
.rb-step-name{font-size:18px;font-weight:700;fill:var(--fg,#18271d)}.rb-cite,.rb-foot{font-size:12px}
.rb-owner{fill:none;stroke:var(--muted,#78887e);stroke-width:1.5}
.rb-flow{fill:none;stroke:var(--key,#157f3d);stroke-width:2.3;stroke-linejoin:round}
.rb-flow-hit{fill:none;stroke:transparent;stroke-width:14;pointer-events:stroke}
.rb-label-hit{fill:transparent;pointer-events:all}
.rb-leader{stroke:var(--key,#157f3d);stroke-opacity:.45;stroke-dasharray:2 3}
.rb-label{fill:var(--key,#116b35);font-size:13px;font-weight:650}.rb-tip{fill:var(--key,#157f3d)}
.rb-link{cursor:pointer;text-decoration:none}
.rb-link:hover .rb-card,.rb-link:focus .rb-card{fill:var(--key-bg,#eaf5ee);stroke:var(--key,#157f3d);stroke-width:2.5}
.rb-connection:hover .rb-flow,.rb-connection:focus-within .rb-flow{stroke-width:4}
.rb-link:hover .rb-label,.rb-link:focus .rb-label{text-decoration:underline}
""".strip()


def svg_diagram(model):
    process = model["process"]
    edges = process["edges"]
    nodes = ordered_nodes(process["nodes"], edges)
    by_id = {n["id"]: n for n in nodes}
    slug = model["slug"]
    actor_x, actor_w, spine = 18, 152, 187
    card_x, card_w = 206, 248
    right = card_x + card_w
    label_lines = {e["id"]: lines(e["target"] + " · " + e["label"], 29) for e in edges}
    incident = defaultdict(list)
    for e in edges:
        incident[e["source"]].append(e)
        incident[e["target"]].append(e)

    rows, ports, y = {}, {}, 44
    for n in nodes:
        key = n["id"]
        name = lines(n["name"], 24)
        cite = lines(" · ".join(b["article"] for b in n["legal_basis"]), 34)
        actor = lines(n["actor"], 17)
        slots = [(e["id"], max(26, 4 + 15 * len(label_lines[e["id"]])) if e["source"] == key else 16)
                 for e in incident[key]]
        size = max(40 + 22 * len(name) + 15 * len(cite), 26 + 18 * len(actor), sum(s for _, s in slots) + 14)
        mid = y + size // 2
        rows[key] = (y, size, mid, actor, name, cite)
        pos = mid - sum(s for _, s in slots) // 2
        for edge_id, space in slots:
            ports[(key, edge_id)] = pos + space // 2
            pos += space
        y += size + 16

    tracks, routing = [], {}
    for e in edges:
        a, b = (ports[(e[k], e["id"])] for k in ("source", "target"))
        lo, hi = sorted((a, b))
        track = next((i for i, intervals in enumerate(tracks)
                      if all(hi + 6 < start or end + 6 < lo for start, end in intervals)), len(tracks))
        if track == len(tracks):
            tracks.append([])
        tracks[track].append((lo, hi))
        routing[e["id"]] = (a, b, right + 24 + 16 * track)

    label_x = right + 29 + 16 * len(tracks)
    width = label_x + 225 if edges else right + 18
    height = y + 32
    root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "width": str(width), "height": str(height),
        "viewBox": f"0 0 {width} {height}", "data-reviewed-diagram": slug, "class": "reviewed-svg",
        "role": "group", "aria-labelledby": f"map-title-{slug} map-desc-{slug}",
        "font-family": "-apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"})
    element(root, "title", id=f"map-title-{slug}").text = model["name"] + " 업무구조도"
    element(root, "desc", id=f"map-desc-{slug}").text = model["publication"]["scope"]
    element(root, "style").text = STYLE
    element(root, "rect", width=width, height=height).set("class", "rb-bg")
    write_text(root, actor_x, 25, "rb-head", ["담당 주체"])
    write_text(root, card_x, 25, "rb-head", ["확인된 단계"])
    if edges:
        write_text(root, label_x, 25, "rb-head", ["연결 조건"])
        defs = element(root, "defs")
        marker = element(defs, "marker", id="flow-"+slug, viewBox="0 0 10 10", refX=9, refY=5,
                         markerWidth=9, markerHeight=9, markerUnits="userSpaceOnUse", orient="auto")
        element(marker, "path", d="M0 0 L10 5 L0 10 Z").set("class", "rb-tip")
    element(root, "line", x1=12, y1=35, x2=width-12, y2=35).set("class", "rb-rule")

    for i, n in enumerate(nodes):
        key = n["id"]
        top, size, mid, actor, name, cite = rows[key]
        if i == 0 or nodes[i-1]["actor"] != n["actor"]:
            last = i
            while last + 1 < len(nodes) and nodes[last+1]["actor"] == n["actor"]:
                last += 1
            end = rows[nodes[last]["id"]][2]
            group = element(root, "g", data_diagram_actor=n["actor"])
            ah = 18 * len(actor) + 20
            element(group, "rect", x=actor_x, y=mid-ah//2, width=actor_w, height=ah, rx=8).set("class", "rb-actor")
            write_text(group, actor_x+10, mid-ah//2+25, "rb-actor-name", actor, 18)
            element(group, "path", d=f"M{actor_x+actor_w} {mid} H{spine} V{end}").set("class", "rb-owner")
        element(root, "line", x1=spine, x2=card_x, y1=mid, y2=mid,
                data_actor_step=key, data_actor=n["actor"]).set("class", "rb-owner")
        ref = n["legal_basis"][0]
        node = element(root, "a", href=ref.get("archiveUrl") or ref["url"], target="_blank", rel="noopener", tabindex=0,
                       data_diagram_node=key, aria_label=n["name"]+" 근거 보기")
        node.set("class", "rb-link")
        element(node, "title").text = f'{n["actor"]} · {n["action"]} · {ref["law"]} {ref["article"]}'
        element(node, "rect", x=card_x, y=top, width=card_w, height=size, rx=9).set("class", "rb-card")
        write_text(node, card_x+13, top+17, "rb-id", [key])
        write_text(node, card_x+13, top+40, "rb-step-name", name, 22)
        write_text(node, card_x+13, top+39+22*len(name), "rb-cite", cite, 15)

    for e in edges:
        eid, start, end = e["id"], e["source"], e["target"]
        sy, ty, rail = routing[eid]
        ref = e["legal_basis"][0]
        url = ref.get("archiveUrl") or ref["url"]
        group = element(root, "g")
        group.set("class", "rb-connection")
        route = element(group, "a", href=url, target="_blank", rel="noopener", tabindex=-1,
                        data_diagram_route=eid, aria_hidden="true")
        route.set("class", "rb-link")
        points = f"M{right+1} {sy} H{rail} V{ty} H{right+2}"
        element(route, "path", d=points).set("class", "rb-flow-hit")
        element(route, "path", d=points, marker_end=f"url(#flow-{slug})").set("class", "rb-flow")
        element(group, "line", x1=rail+3, x2=label_x-5, y1=sy, y2=sy).set("class", "rb-leader")
        link = element(group, "a", href=url, target="_blank", rel="noopener", tabindex=0,
                       data_diagram_edge=eid, data_source=start, data_target=end,
                       aria_label=f'{start}에서 {end} · {e["label"]} 연결 근거 보기')
        link.set("class", "rb-link")
        element(link, "title").text = f'{by_id[start]["name"]} → {by_id[end]["name"]} · {e["label"]} · {ref["law"]} {ref["article"]}'
        label = label_lines[eid]
        hit_height = max(24, 2 + len(label)*15)
        element(link, "rect", x=label_x-4, y=sy-hit_height//2, width=216, height=hit_height).set("class", "rb-label-hit")
        write_text(link, label_x, sy + 4 - (len(label)-1)*15//2, "rb-label", label, 15)

    element(root, "line", x1=12, y1=y+1, x2=width-12, y2=y+1).set("class", "rb-rule")
    write_text(root, actor_x, y+21, "rb-foot", [model["name"] + " · 항목 대조 " + model["asOfDate"]])
    return ET.tostring(root, encoding="unicode")


def write_boards(models, directory, *, shard=0, count=1):
    directory.mkdir(parents=True, exist_ok=True)
    names = {m["slug"] + ".svg" for m in models}
    for path in directory.glob("*.svg"):
        if path.name not in names:
            path.unlink(missing_ok=True)
    for i, model in enumerate(sorted(models, key=lambda m: m["slug"])):
        if i % count == shard:
            (directory / (model["slug"] + ".svg")).write_text(svg_diagram(model) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse
    from publication import ROOT, reviewed_catalog, sync_public_data

    parser = argparse.ArgumentParser()
    parser.add_argument("--shard", default="0/1")
    args = parser.parse_args()
    index, total = map(int, args.shard.split("/"))
    if not 0 <= index < total:
        parser.error("--shard requires a zero-based INDEX/COUNT")
    models = reviewed_catalog()
    sync_public_data(models, check=True)
    write_boards(models, ROOT / "site" / "boards", shard=index, count=total)
    print(f"공개 업무구조도 {sum(1 for i in range(len(models)) if i % total == index)}개 생성")
