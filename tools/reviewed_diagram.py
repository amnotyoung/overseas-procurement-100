"""Render source-backed decisions and handoffs as a self-contained, accessible SVG."""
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


def render_label(parent, style, content, x, baseline, size, leading):
    text = element(parent, "text", x=x, y=baseline, font_size=size)
    text.set("class", style)
    for index, line in enumerate(content):
        element(text, "tspan", x=x, dy=leading if index else 0).text = line
    return text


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
.rb-bg,.rb-card{fill:var(--bg,#fff)}.rb-card{stroke:var(--line,#c8d7d0);stroke-width:1.2}
.rb-rule{stroke:var(--line,#d5dfd9)}
.rb-title,.rb-name,.rb-value{fill:var(--fg,#172b23)}.rb-title,.rb-name{font-weight:750}
.rb-value{font-weight:500}.rb-value[data-number]{fill:var(--key,#186541);font-weight:750}
.rb-actor,.rb-condition,.rb-destination{fill:var(--key,#186541);font-weight:650}
.rb-overview-card{fill:var(--key-bg,#e7f2ec);stroke:var(--key,#186541);stroke-opacity:.28}
.rb-link:hover .rb-overview-card,.rb-link:focus .rb-overview-card{stroke-opacity:1;stroke-width:2}
.rb-label,.rb-cite,.rb-foot{fill:var(--muted,#4a6155)}.rb-label{font-weight:650}
.rb-link{cursor:pointer;text-decoration:none}.rb-link:focus .rb-card,.rb-link:hover .rb-card{stroke:var(--key,#186541);stroke-width:2.5}
.rb-link:focus .rb-condition,.rb-link:hover .rb-condition,.rb-link:focus .rb-destination,.rb-link:hover .rb-destination{text-decoration:underline}
.rb-flow{fill:none;stroke:var(--key,#21704e);stroke-width:2;stroke-linejoin:round}.rb-tip{fill:var(--key,#21704e)}
.rb-flow-hit{fill:none;stroke:transparent;stroke-width:14;pointer-events:stroke}.rb-hit{fill:transparent;pointer-events:all}
.rb-result{fill:var(--key-bg,#e7f2ec)}
""".strip()


def wrap_to(text, room, size):
    return lines(text, max(4, int(room / (size * .56))))


def linked(parent, url, description, *, external=True, **attrs):
    anchor = element(parent, "a", href=url, aria_label=description, **attrs)
    anchor.set("class", "rb-link")
    if external:
        anchor.set("target", "_blank")
        anchor.set("rel", "noopener")
    return anchor


def edge_tracks(nodes, edges):
    positions = {node["id"]: i for i, node in enumerate(nodes)}
    tracks, assigned = [], {}
    for edge in edges:
        lo, hi = sorted(positions[edge[k]] for k in ("source", "target"))
        track = next((i for i, ranges in enumerate(tracks)
                      if all(hi < start or end < lo for start, end in ranges)), len(tracks))
        if track == len(tracks):
            tracks.append([])
        tracks[track].append((lo, hi))
        assigned[edge["id"]] = track
    return assigned, len(tracks)


def draw_schedule(group, selected, edges, uid, left, width, top, narrow):
    """Place the project years beside their milestones. Connect only cited neighbors."""
    name_size, size = (17, 14) if narrow else (19, 16)
    period_width = 76 if narrow else 132
    axis = left + period_width + 9
    x = axis + (13 if narrow else 20)
    room = width - left - x - 9
    previous, previous_y = None, 0
    pairs = {(e["source"], e["target"]): e["id"] for e in edges}
    for node, fields in selected:
        key = node["id"]
        period = next(f for f in fields if f["label"] in {"시기", "착수 연도"})
        date_lines = wrap_to(period["value"], period_width - 6, size)
        card = linked(group, "#" + uid + "-" + key, node["name"] + " 상세로 이동",
                      external=False, tabindex=0, data_diagram_summary=key)
        hit = element(card, "rect", x=left, y=top, width=width-2*left, rx=5)
        hit.set("class", "rb-hit")
        date_group = element(card, "g", data_overview_fact=period["label"])
        render_label(date_group, "rb-actor", date_lines, left+2, top+size+5, size, size+4)
        names = wrap_to(node["name"], room, name_size)
        render_label(card, "rb-name", names, x, top+name_size+4, name_size, name_size+4)
        pin_y = top + 5 + name_size//2
        y = top + 9 + len(names)*(name_size+4)
        for detail in fields:
            if detail is period:
                continue
            detail_group = element(card, "g", data_overview_fact=detail["label"])
            values = wrap_to(detail["value"], room, size)
            render_label(detail_group, "rb-value", values, x, y+size, size, size+4)
            y += len(values)*(size+4)
        bottom = max(y, top + 8 + len(date_lines)*(size+4)) + 9
        hit.set("height", str(bottom-top))
        if (previous, key) in pairs:
            line = element(group, "path", d=f"M{axis} {previous_y+5} V{pin_y-7}",
                           data_summary_edge=pairs[previous, key], marker_end="url(#flow-" + uid + ")")
            line.set("class", "rb-flow")
        element(card, "circle", cx=axis, cy=pin_y, r=4).set("class", "rb-tip")
        previous, previous_y = key, pin_y
        top = bottom + 2
    return top + 12


def draw_overview(root, nodes, edges, uid, left, width, top, narrow):
    selected = [(node, [f for f in node["facts"] if f.get("overview")]) for node in nodes]
    selected = [(node, fields) for node, fields in selected if fields]
    if len(selected) < 2:
        return top
    schedule = all(any(f["label"] in {"시기", "착수 연도"} for f in fields) for _, fields in selected)
    heading = "추진 일정" if schedule else "주요 판단 기준"
    overview = element(root, "g", data_diagram_overview="schedule" if schedule else "decisions",
                       role="group", aria_label=heading)
    render_label(overview, "rb-actor", [heading], left + 5, top + 13, 14, 18)
    top += 23
    if schedule:
        return draw_schedule(overview, selected, edges, uid, left, width, top, narrow)
    columns = 1 if narrow else 2
    tile = (width - 2 * left - (columns-1)*8) // columns
    name_size, size = (16, 14) if narrow else (18, 16)
    for start in range(0, len(selected), columns):
        backs = []
        for col, (node, fields) in enumerate(selected[start:start+columns]):
            x, key = left + col * (tile+8), node["id"]
            card = linked(overview, "#" + uid + "-" + key, node["name"] + " 상세로 이동",
                          external=False, tabindex=0, data_diagram_summary=key)
            back = element(card, "rect", x=x, y=top, width=tile, rx=7)
            back.set("class", "rb-overview-card")
            y = top + 8
            name = wrap_to(node["name"], tile-22, name_size)
            render_label(card, "rb-name", name, x+11, y+name_size, name_size, name_size+4)
            y += len(name)*(name_size+4) + 5
            for f in fields:
                field = element(card, "g", data_overview_fact=f["label"])
                label = wrap_to(f["label"], tile-22, size-1)
                render_label(field, "rb-label", label, x+11, y+size-1, size-1, size+3)
                y += len(label)*(size+3)
                answer = wrap_to(f["value"], tile-22, size)
                render_label(field, "rb-actor", answer, x+11, y+size, size, size+4)
                y += len(answer)*(size+4) + 5
            backs.append((back, y))
        bottom = max(y for _, y in backs) + 6
        for back, _ in backs:
            back.set("height", str(bottom-top))
        top = bottom + 8
    return top + 9


def svg_diagram(model, *, narrow=False):
    process = model["process"]
    edges = process["edges"]
    nodes = ordered_nodes(process["nodes"], edges)
    by_id = {node["id"]: node for node in nodes}
    slug = model["slug"]
    layout = "narrow" if narrow else "wide"
    uid = slug + "-" + layout
    width, left, pad = (345, 6, 12) if narrow else (760, 14, 20)
    body_size, name_size, detail_size = (17, 21, 13) if narrow else (18, 23, 15)
    step_line, body_line = name_size + 5, body_size + 6
    assigned, track_count = edge_tracks(nodes, edges)
    gap = 7 if narrow else 12
    right = width - left - (10 + gap * track_count if edges else 0)
    inner = right - left - 2 * pad
    text_x = left + pad
    label_width = 176
    incoming, outgoing = defaultdict(list), defaultdict(list)
    for edge in edges:
        incoming[edge["target"]].append(edge)
        outgoing[edge["source"]].append(edge)

    root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "width": str(width),
        "data-reviewed-diagram": slug, "data-layout": layout, "class": "reviewed-svg",
        "role": "group", "aria-labelledby": "map-title-" + uid + " map-desc-" + uid,
        "font-family": "-apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"})
    element(root, "title", id="map-title-" + uid).text = model["name"] + " 업무구조도"
    element(root, "desc", id="map-desc-" + uid).text = model["publication"]["scope"]
    element(root, "style").text = STYLE
    background = element(root, "rect", width="100%", height="100%")
    background.set("class", "rb-bg")
    title = wrap_to(model["name"], width - 2 * left - 12, name_size)
    render_label(root, "rb-title", title, left + 5, name_size + 6, name_size, step_line)
    scope = wrap_to(model["publication"]["scope"], width - 2 * left - 12, detail_size)
    scope_top = 13 + len(title) * step_line
    render_label(root, "rb-foot", scope, left + 5, scope_top + detail_size, detail_size, detail_size + 5)
    top = scope_top + len(scope) * (detail_size + 5) + 15
    top = draw_overview(root, process["nodes"], edges, uid, left, width, top, narrow)
    if edges:
        marker = element(element(root, "defs"), "marker", id="flow-" + uid, viewBox="0 0 10 10",
                         refX=9, refY=5, markerWidth=8, markerHeight=8, markerUnits="userSpaceOnUse", orient="auto")
        element(marker, "path", d="M0 0 L10 5 L0 10 Z").set("class", "rb-tip")

    ports = {}
    for n in nodes:
        key, ref = n["id"], n["legal_basis"][0]
        node = linked(root, ref.get("archiveUrl") or ref["url"], n["actor"] + " · " + n["name"] + " · " +
                      " / ".join(f['label'] + " " + f['value'] for f in n["facts"]) + " · 근거 보기",
                      tabindex=0, data_diagram_node=key, id=uid + "-" + key)
        face = element(node, "rect", x=left, y=top, width=right-left, rx=9)
        face.set("class", "rb-card")
        y = top + 10
        title_lines = wrap_to(n["name"], inner, name_size)
        render_label(node, "rb-name", title_lines, text_x, y+name_size, name_size, step_line)
        y += len(title_lines) * step_line + 4
        actor = element(node, "g", data_actor_step=key, data_diagram_actor=n["actor"])
        actor_lines = wrap_to(n["actor"], inner, detail_size)
        render_label(actor, "rb-actor", actor_lines, text_x, y+detail_size, detail_size, detail_size+4)
        for index, edge in enumerate(incoming[key]):
            ports[(key, edge["id"])] = top + 12 + index * 7
        y += len(actor_lines) * (detail_size + 4) + 10
        for fact in n["facts"]:
            group = element(node, "g", data_diagram_fact=key)
            line = element(group, "line", x1=text_x, x2=right-pad, y1=y, y2=y)
            line.set("class", "rb-rule")
            labels = wrap_to(fact["label"], inner if narrow else label_width - 20, detail_size)
            values = wrap_to(fact["value"], inner if narrow else inner-label_width, body_size)
            render_label(group, "rb-label", labels, text_x, y+8+detail_size, detail_size, detail_size+4)
            if narrow:
                value_x, value_top = text_x, y + 8 + len(labels)*(detail_size+4) + 2
                height = value_top - y + len(values)*body_line + 7
            else:
                value_x, value_top = text_x + label_width, y + 7
                height = 14 + max(len(labels)*(detail_size+4), len(values)*body_line)
            value_text = render_label(group, "rb-value", values, value_x, value_top+body_size, body_size, body_line)
            if len(fact["value"]) <= 10 and any(c.isdigit() for c in fact["value"]):
                value_text.set("data-number", "")
            y += height
        cites = wrap_to(" · ".join(b["article"] for b in n["legal_basis"]), inner, detail_size)
        render_label(node, "rb-cite", cites, text_x, y+detail_size+4, detail_size, detail_size+4)
        y += len(cites)*(detail_size+4) + 12

        for edge in outgoing[key]:
            eid = edge["id"]
            dest = by_id[edge["target"]]["name"]
            source = edge["legal_basis"][0]
            edge_size = detail_size + 1
            condition_width = (inner if narrow else inner//2) - 10
            condition = wrap_to(edge["label"], condition_width, edge_size)
            destination = wrap_to("→ " + dest, inner-10 if narrow else inner-condition_width-24, edge_size)
            cy = y + 8
            dest_y = cy + len(condition)*(edge_size+4) + 3 if narrow else cy
            dest_x = text_x if narrow else text_x + condition_width + 12
            bottom = max(cy + len(condition)*(edge_size+4), dest_y + len(destination)*(edge_size+4)) + 8
            ports[(key,eid)] = (y + bottom)//2
            edge_group = element(root, "g")
            element(edge_group, "rect", x=left+1, y=y, width=right-left-2, height=bottom-y, rx=4).set("class","rb-result")
            condition_link = linked(edge_group, source.get("archiveUrl") or source["url"],
                                    edge["label"] + " · 연결 근거 보기", tabindex=0, data_diagram_edge=eid,
                                    data_source=key, data_target=edge["target"])
            hit_width = right - pad - text_x if narrow else condition_width + 6
            hit_height = dest_y-cy if narrow else bottom-y
            element(condition_link, "rect", x=text_x-3, y=y, width=hit_width,
                    height=max(24,hit_height)).set("class","rb-hit")
            render_label(condition_link, "rb-condition", condition, text_x, cy+edge_size, edge_size, edge_size+4)
            target = linked(edge_group, "#" + uid + "-" + edge["target"], dest + " 단계로 이동", external=False,
                            tabindex=0, data_diagram_jump=eid)
            element(target, "rect", x=dest_x-3, y=dest_y-2, width=right-pad-dest_x+4,
                    height=max(24,bottom-dest_y+2)).set("class","rb-hit")
            render_label(target, "rb-destination", destination, dest_x, dest_y+edge_size, edge_size, edge_size+4)
            y = bottom
        face.set("height", str(y-top))
        top = y + (16 if narrow else 20)

    for e in edges:
        eid = e["id"]
        ref = e["legal_basis"][0]
        anchor = linked(root, ref.get("archiveUrl") or ref["url"], e["label"],
                        tabindex=-1, data_diagram_route=eid, aria_hidden="true")
        track = right + 8 + assigned[eid]*gap
        d = f"M{right+1} {ports[(e['source'],eid)]} H{track} V{ports[(e['target'],eid)]} H{right+2}"
        element(anchor, "path", d=d).set("class", "rb-flow-hit")
        element(anchor, "path", d=d, marker_end="url(#flow-" + uid + ")").set("class","rb-flow")
    for source in model["verification"]["sources"]:
        source_lines = wrap_to(source["law"] + " · " + source["edition"], width - 2 * left - 12, detail_size)
        source_link = linked(root, source.get("archiveUrl") or source["officialUrl"], source["law"] + " 원문")
        render_label(source_link, "rb-cite", source_lines, left + 5, top + detail_size, detail_size, detail_size + 4)
        top += len(source_lines) * (detail_size + 4) + 3
    render_label(root, "rb-foot", ["원문 대조 " + model["asOfDate"]], left + 5, top + 12, 12, 15)
    height = top + 22
    root.set("height", str(height))
    root.set("viewBox", f"0 0 {width} {height}")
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
