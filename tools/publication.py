"""Build the public catalogue exclusively from individually reviewed statements."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, datetime
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT / "research" / "data"
REGISTER = ROOT / "publication"
PUBLIC = ROOT / "data"
AXES = {"bidding": "bidding-system", "governance": "procurement-governance", "pipeline": "oda-project-pipeline"}
BUILDING = ("site-urban", "permit-environment", "control-completion")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def required_text(record, keys, where):
    for key in keys:
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise ValueError(f"{where}: missing {key}")


def https_url(value):
    url = urlsplit(value)
    return url.scheme == "https" and bool(url.hostname) and not url.username and not url.password


def reviewed_facts(step):
    """Keep each displayed answer tied to the reviewed wording for this step."""
    facts = step.get("facts")
    if not isinstance(facts, list) or not facts:
        raise ValueError(f"{step['id']}: missing diagram facts")
    labels = set()
    number = r"\d+(?:[.,]\d+)*"
    reviewed_numbers = set(re.findall(number, step["action"]))
    for fact in facts:
        if (not isinstance(fact, dict) or set(fact) - {"label", "value", "overview"}
                or ("overview" in fact and fact["overview"] is not True)):
            raise ValueError(f"{step['id']}: invalid diagram fact")
        required_text(fact, ("label", "value"), step["id"])
        if fact["label"] in labels or fact["value"] not in step["action"]:
            raise ValueError(f"{step['id']}: duplicate label or diagram answer absent from reviewed action")
        if set(re.findall(number, fact["label"])) - reviewed_numbers:
            raise ValueError(f"{step['id']}: diagram label contains an unreviewed number")
        labels.add(fact["label"])
    return facts


def map_fields(step, facts):
    # Earlier reviews can still be rendered from their verified action alone.
    stage = step.get("feature", step["name"])
    purpose = step.get("purpose", step["action"])
    emphasis = step.get("emphasis", "normal")
    signals = step.get("signals", [])
    outcomes = step.get("outcomes", [])
    if not all(isinstance(s, str) and s.strip() for s in (stage, purpose)):
        raise ValueError(f"{step['id']}: empty workflow feature or purpose")
    numbers = r"\d+(?:[.,]\d+)*"
    if set(re.findall(numbers, purpose)) - set(re.findall(numbers, step["action"])):
        raise ValueError(f"{step['id']}: node purpose contains an unreviewed number")
    if emphasis not in {"normal", "lead", "key", "bottleneck", "loop"}:
        raise ValueError(f"{step['id']}: unknown map emphasis")
    if not isinstance(signals, list) or not isinstance(outcomes, list):
        raise ValueError(f"{step['id']}: invalid map fact list")
    selected = signals + outcomes
    if (not all(isinstance(s, str) for s in selected) or len(outcomes) == 1
            or len(selected) != len(set(selected)) or set(selected) - {f["label"] for f in facts}):
        raise ValueError(f"{step['id']}: map signal must identify a reviewed fact")
    return {"stage": stage, "purpose": purpose, "emphasis": emphasis, "signals": signals, "outcomes": outcomes}


def feature_stages(nodes):
    stages = list(dict.fromkeys(n["stage"] for n in nodes))
    def order(stage):
        match = re.match(r"^G(\d+) ", stage)
        return int(match.group(1)) if match else float("inf")
    return sorted(stages, key=order)


@lru_cache(maxsize=8)
def pdf_pages(path, expected_hash):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise ValueError(f"Unreviewed PDF edition: {path.name}")
    text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], encoding="utf-8")
    return [re.sub(r"\s+", "", page) for page in text.split("\f")]


def identities():
    inventory = read(RESEARCH / "manifest.json")
    names = {}
    for country in inventory["countries"]:
        for axis, entry in country["institutions"].items():
            names[entry["slug"]] = (country, axis, list(AXES).index(axis) + 1)
        if not country.get("isDonor"):
            for index, axis in enumerate(BUILDING, 4):
                names[f"{country['slug']}-{axis}-construction-regulations"] = (country, axis, index)
    return names


def review_hash(entry, sources):
    used = {ref["source"] for step in entry["steps"] for ref in step["references"]}
    return digest({"model": entry, "sources": {key: sources[key] for key in sorted(used)}})


def proposals():
    return [entry for path in sorted((REGISTER / "models").glob("*.json")) for entry in read(path)]


def reviewed_catalog(as_of=None):
    sources = read(REGISTER / "sources.json")
    reviews = read(REGISTER / "reviews.json")
    entries = proposals()
    candidates = identities()
    today = as_of or datetime.now(ZoneInfo("Asia/Seoul")).date()
    withdrawals = read(REGISTER / "withdrawals.json")
    for item in withdrawals:
        required_text(item, ("sha256", "effectiveOn", "reason", "officialUrl", "locator"), "withdrawal")
        if not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]) or not https_url(item["officialUrl"]):
            raise ValueError("Invalid withdrawal record")
    withdrawn = {item["sha256"] for item in withdrawals if date.fromisoformat(item["effectiveOn"]) <= today}
    for key, source in sources.items():
        required_text(source, ("title", "publisher", "kind", "edition", "url", "statusUrl", "checkedOn", "country"), key)
        if source["kind"] not in {"law", "official-guidance", "edition"} or not all(https_url(source[k]) for k in ("url", "statusUrl")):
            raise ValueError(f"{key}: invalid official source")
        if date.fromisoformat(source["checkedOn"]) > today or not re.fullmatch(r"[0-9a-f]{64}", source["sha256"]):
            raise ValueError(f"{key}: invalid review date or source fingerprint")
        if source.get("effectiveOn") and date.fromisoformat(source["effectiveOn"]) > date.fromisoformat(source["checkedOn"]):
            raise ValueError(f"{key}: not effective on the date of review")
        for proof in source.get("statusProof", []):
            required_text(proof, ("url", "title", "field", "value"), key)
            if not https_url(proof["url"]):
                raise ValueError(f"{key}: invalid official status record URL")
    seen = set()
    models = []
    for entry in entries:
        slug = entry["slug"]
        if slug not in candidates or slug in seen or not entry["steps"]:
            raise ValueError(f"{slug}: unknown, duplicate or empty model")
        seen.add(slug)
        country, axis, priority = candidates[slug]
        required_text(entry, ("name", "scope", "checkedOn"), slug)
        if "workflow" in entry:
            required_text(entry, ("workflow",), slug)
        review_day = date.fromisoformat(entry["checkedOn"])
        if review_day > today:
            raise ValueError(f"{slug}: review date in the future")
        if reviews.get(slug) != review_hash(entry, sources):
            raise ValueError(f"{slug}: public wording or source differs from the reviewed edition")
        node_ids = set()
        model_sources = {}
        nodes = []
        for step in entry["steps"]:
            required_text(step, ("id", "name", "actor", "action"), slug)
            if "workflow" in entry:
                required_text(step, ("feature", "purpose"), slug)
            nid = step["id"]
            if not re.fullmatch(r"(?:P|B)[0-9]{2,3}", nid) or nid in node_ids or not step["references"]:
                raise ValueError(f"{slug}/{nid}: duplicate or invalid step, or missing evidence")
            node_ids.add(nid)
            if any(sources[ref["source"]]["sha256"] in withdrawn for ref in step["references"]):
                continue
            bases = []
            for ref in step["references"]:
                key = ref["source"]
                source = sources[key]
                required_text(ref, ("locator",), slug)
                if source["country"] != ("KOICA" if source["kind"] == "edition" else country["iso3"]) or date.fromisoformat(source["checkedOn"]) > review_day:
                    raise ValueError(f"{slug}/{nid}: wrong jurisdiction or unchecked edition")
                url = source["url"]
                if source["kind"] == "edition":
                    if axis != "pipeline" or country["sourceDocument"] != key:
                        raise ValueError(f"{slug}/{nid}: guide scope mismatch")
                    lo, hi = map(int, country["pdfPages"].split("-"))
                    page, witness = ref["page"], ref["witness"]
                    pages = pdf_pages(ROOT / source["path"], source["sha256"])
                    phrase = re.sub(r"\s+", "", witness)
                    if not (lo <= page <= hi and len(phrase) >= 10 and phrase in pages[page - 1]):
                        raise ValueError(f"{slug}/{nid}: excerpt absent on cited original PDF page {page}")
                    if ref["locator"] != f"PDF {page}면":
                        raise ValueError(f"{slug}/{nid}: contradictory PDF locator")
                    url += f"#page={page}"
                archive_url = None
                if source.get("snapshot"):
                    path = (ROOT / source["snapshot"]).resolve()
                    if (ROOT / "sources" / "laws").resolve() not in path.parents or not https_url(source["snapshotUrl"]):
                        raise ValueError(f"{key}: invalid archived official document")
                    pages = pdf_pages(path, source["sha256"])
                    page = ref["page"]
                    witness = re.sub(r"\s+", "", ref["witness"])
                    if not (type(page) is int and 1 <= page <= len(pages) and len(witness) >= 10
                            and witness in pages[page - 1] and f"PDF {page}면" in ref["locator"]):
                        raise ValueError(f"{slug}/{nid}: official text absent on referenced archive page")
                    archive_url = f'{source["snapshotUrl"]}#page={page}'
                model_sources[key] = source
                bases.append({"sourceId": key, "law": source["title"], "article": ref["locator"], "url": url,
                              "kind": source["kind"], "edition": source["edition"], "publisher": source["publisher"]})
                if archive_url:
                    bases[-1]["archiveUrl"] = archive_url
            facts = reviewed_facts(step)
            nodes.append({"id": nid, "name": step["name"], "actor": step["actor"], "action": step["action"],
                          "type": "action", "status": "done", "lane": step["actor"],
                          "legal_basis": bases, "facts": facts, **map_fields(step, facts)})
            if step.get("correction"):
                nodes[-1]["correction"] = step["correction"]
        edges = reviewed_edges(entry, node_ids, nodes, sources, today)
        if nodes:
            models.append(make_model(entry, country, axis, priority, nodes, edges, model_sources))
    if seen != set(reviews):
        raise ValueError("The publication register and its reviewed model IDs differ")
    return models


def reviewed_edges(entry, declared_ids, nodes, sources, as_of):
    published = {node["id"]: node for node in nodes}
    pairs = set()
    result = []
    transitions = entry.get("transitions", [])
    if not isinstance(transitions, list):
        raise ValueError(f"{entry['slug']}: transitions must be a list")
    for edge in transitions:
        if not isinstance(edge, dict):
            raise ValueError(f"{entry['slug']}: invalid transition")
        required_text(edge, ("source", "target", "label", "checkedOn"), entry["slug"])
        start, end = edge["source"], edge["target"]
        if start not in declared_ids or end not in declared_ids or start == end or (start, end) in pairs:
            raise ValueError(f"{entry['slug']}: invalid or duplicate transition {start} → {end}")
        pairs.add((start, end))
        ref = edge.get("basis", {})
        if not isinstance(ref, dict):
            raise ValueError(f"{entry['slug']}: invalid transition citation")
        required_text(ref, ("step", "source", "locator"), f"{entry['slug']}/{start}-{end}")
        reviewed_on = date.fromisoformat(edge["checkedOn"])
        if (ref["step"] not in (start, end) or ref["source"] not in sources
                or not date.fromisoformat(sources[ref["source"]]["checkedOn"]) <= reviewed_on <= as_of):
            raise ValueError(f"{entry['slug']}: invalid transition evidence or review date")
        if start not in published or end not in published:
            continue
        basis = [b for b in published[ref["step"]]["legal_basis"]
                 if b["sourceId"] == ref["source"] and b["article"] == ref["locator"]]
        if len(basis) != 1:
            raise ValueError(f"{entry['slug']}: missing reviewed transition evidence for {start} → {end}")
        kind = edge.get("type", "sequence")
        if kind not in {"sequence", "message", "loop"}:
            raise ValueError(f"{entry['slug']}: unknown transition type")
        result.append({"id": f"{start}-{end}", "source": start, "target": end, "type": kind,
                       "label": edge["label"], "checkedOn": edge["checkedOn"], "legal_basis": basis})
    return result


def make_model(entry, country, axis, priority, nodes, edges, sources):
    scope = entry["scope"]
    workflow = entry.get("workflow", scope)
    if len(nodes) < len(entry["steps"]):
        workflow = " ".join(n["purpose"] for n in nodes)
    kinds = {s["kind"] for s in sources.values()}
    coverage = "공식 원문 확인 범위"
    if kinds == {"edition"}:
        coverage = "자료집 판본 대조"
    elif kinds == {"law"}:
        coverage = "법령·규정 조문 대조"
    elif kinds == {"official-guidance"}:
        coverage = "기관 운영안내 대조"
    actors = list(dict.fromkeys(n["actor"] for n in nodes))
    refs = []
    for key, src in sources.items():
        clauses = list(dict.fromkeys(b["article"] for n in nodes for b in n["legal_basis"] if b["sourceId"] == key))
        refs.append({"id": key, "law": src["title"], "officialName": src["title"], "publisher": src["publisher"],
                     "officialUrl": src["url"], "statusUrl": src["statusUrl"], "edition": src["edition"],
                     "kind": src["kind"], "retrievedOn": src["checkedOn"], "sha256": src["sha256"],
                     "articlesChecked": ", ".join(clauses)})
        if "instrumentKind" in src:
            refs[-1]["instrumentKind"] = src["instrumentKind"]
        if "snapshotUrl" in src:
            refs[-1]["archiveUrl"] = src["snapshotUrl"]
    verified = "article-verified" if kinds == {"law"} else "source-document"
    return {
        "slug": entry["slug"], "countryKey": country["slug"], "name": entry["name"], "oneLiner": scope,
        "axis": "construction" if axis in BUILDING else axis, "axisKey": axis, "priority": priority,
        "type": coverage, "asOfDate": entry["checkedOn"], "status": "full",
        "country": {k: country[k] for k in ("name", "nameEn", "iso3", "region")},
        "publication": {"coverage": "reviewed-steps-only", "label": coverage, "scope": scope, "checkedOn": entry["checkedOn"]},
        "canvas": {"purpose": scope, "applicability": scope, "stakeholders": ", ".join(actors),
                   "legalBasis": [{"law": r["law"], "articles": r["articlesChecked"], "url": r["officialUrl"], "kind": r["kind"]} for r in refs],
                   "authorities": [{"name": a, "role": " · ".join(n["name"] for n in nodes if n["actor"] == a)} for a in actors],
                   "procedure": [n["action"] for n in nodes], "submittedDocuments": [], "entryBarriers": [], "bottlenecks": []},
        "sourceRefs": [{"document": r["law"], "section": r["articlesChecked"], "url": r["officialUrl"]} for r in refs],
        "related": [], "fieldVerification": [], "sourceQuotes": [],
        "verification": {"status": verified, "verifiedAt": entry["checkedOn"], "scope": scope,
                         "method": "공개된 각 항목의 행위와 적용 범위를 표기한 판본과 원문 위치에서 대조했다.",
                         "sources": refs, "discrepancies": [], "unresolved": []},
        "process": {"purpose": workflow, "lanes": actors, "stages": feature_stages(nodes), "nodes": nodes, "edges": edges,
                    "warnings": ["선후관계는 별도로 근거를 확인한 연결에만 표시한다." if edges else
                                 "각 항목은 확인된 범위만 설명한다. 항목 사이의 선후관계와 전체 절차는 별도 확인 대상이다."]},
    }

def construction_pack(models, template):
    country = models[0]["country"]
    nodes, specs, instruments, authorities = [], [], {}, {}
    for model in models:
        for src in model["verification"]["sources"]:
            instruments[src["id"]] = {
                "id": src["id"], "title": src["law"], "titleKo": src["law"], "officialUrl": src["officialUrl"],
                "status": "in_force" if src["kind"] == "law" else "current_official", "scope": "national",
                "kind": src.get("instrumentKind", "official-guidance"),
                "statusCheckedOn": src["retrievedOn"], "statusBasis": src["statusUrl"],
                "edition": src["edition"], "verificationLevel": "article-verified" if src["kind"] == "law" else "source-linked",
            }
        node_ids = []
        for n in model["process"]["nodes"]:
            if n["id"] in node_ids or any(x["id"] == n["id"] for x in nodes):
                raise ValueError(f"Duplicate construction step in country: {n['id']}")
            node_ids.append(n["id"])
            if n["actor"] not in authorities:
                authorities[n["actor"]] = {"id": f"A{len(authorities) + 1:02}", "name": n["actor"], "nameKo": n["actor"]}
            nodes.append({"id": n["id"], "label": n["name"], "action": n["action"], "facts": n["facts"], "lane": n["actor"],
                          "stage": n["stage"], "purpose": n["purpose"], "signals": n["signals"], "outcomes": n["outcomes"],
                          "emphasis": n["emphasis"], "basisScope": "node",
                          "kind": "statutory" if all(b["kind"] == "law" for b in n["legal_basis"]) else "official-guidance",
                          "authorityIds": [authorities[n["actor"]]["id"]],
                          "refs": [{"instrumentId": b["sourceId"], "provisions": [b["article"]]} for b in n["legal_basis"]]})
        specs.append({"id": model["axisKey"], "slug": model["slug"], "name": model["name"],
                      "priority": model["priority"], "oneLiner": model["oneLiner"], "purpose": model["oneLiner"],
                      "procedureScope": model["oneLiner"], "verificationScope": model["oneLiner"],
                      "procedureStatus": "article-linked" if model["verification"]["status"] == "article-verified" else "official-source-linked",
                      "workflow": model["process"]["purpose"], "nodeIds": node_ids, "edges": model["process"]["edges"], "requirementIds": [], "conclusionIds": [],
                      "siteOverlayIds": [], "questionIds": [], "fieldworkChecklistIds": []})
    checked = min(m["asOfDate"] for m in models)
    grade = "law-linked" if all(m["procedureStatus"] == "article-linked" for m in specs) else "source-linked"
    return {
        "slug": models[0]["countryKey"], "schemaVersion": template["schemaVersion"], "country": country, "asOfDate": checked,
        "verification": {"status": grade, "verifiedAt": checked, "method": "제도축별로 공개한 항목과 원문 위치를 대조했다.",
                         "scope": "원문을 확인한 항목에 한정한다.", "limitations": ["개별 필지·사업의 적용 여부는 관할기관이 판단한다."]},
        "publicModels": specs, "processBoard": {"schema_version": 1, "profile": "gov", "title": country["name"]+" 건축 제도",
                         "lanes": list(authorities), "stages": feature_stages(nodes), "nodes": nodes,
                         "edges": [edge for spec in specs for edge in spec["edges"]]},
        "instruments": list(instruments.values()), "authorities": list(authorities.values()),
        "requirements": [], "permitPath": [], "siteOverlays": [], "openQuestions": [], "fieldworkChecklist": [], "reportReadyConclusions": [],
    }


def expected_data(models):
    from procurement_summary import sync_manifest

    models = sorted(models, key=lambda m: (m["countryKey"], m["priority"]))
    template = read(RESEARCH / "manifest.json")
    construction = read(RESEARCH / "construction-regulations/manifest.json")
    countries = {}
    packs = defaultdict(list)
    output = {}
    for model in models:
        slug = model["countryKey"]
        if model["axis"] == "construction":
            packs[slug].append(model)
        else:
            country = countries.setdefault(slug, {"slug": slug, **model["country"], "institutions": {}})
            if model["country"]["iso3"] == "KOR":
                country["isDonor"] = True
            country["institutions"][model["axis"]] = {
                "slug": model["slug"], "status": "done", "coverage": "reviewed-steps-only",
                "verification": model["verification"]["status"], "discrepancies": 0,
            }
            output[Path("institutions") / (model["slug"] + ".json")] = model
    updated = max((m["asOfDate"] for m in models), default=None)
    output[Path("manifest.json")] = {
        "project": template["project"], "schemaVersion": template["schemaVersion"], "updatedAt": updated,
        "description": "공식 원문으로 대조한 항목을 범위별로 수록한다.",
        "axes": [{k: a[k] for k in ("key", "suffix", "name")} for a in template["axes"]],
        "sourceDocuments": list({
            s["id"]: {k: v for k, v in s.items() if k != "articlesChecked"}
            for m in models if m["axis"] != "construction" for s in m["verification"]["sources"]
        }.values()),
        "countries": list(countries.values()),
    }
    output[Path("manifest.json")]["progress"] = {
        "countriesPublished": sum(not c.get("isDonor", False) for c in countries.values()),
        "donorsPublished": sum(bool(c.get("isDonor")) for c in countries.values()),
        "institutionsPublished": sum(len(c["institutions"]) for c in countries.values()),
        "stepsPublished": sum(len(m["process"]["nodes"]) for m in models if m["axis"] != "construction"),
        "coverage": "reviewed-steps-only",
        "note": "완료 수치는 표시한 범위의 공개 모델을 센다. 국가 완료는 공통 조달 3축에 각각 공개 항목이 있는 경우이다.",
    }
    sync_manifest(output[Path("manifest.json")], [m for m in models if m["axis"] != "construction"])
    entries = []
    for slug, group in sorted(packs.items()):
        pack = construction_pack(group, construction)
        output[Path("construction-regulations") / (slug + ".json")] = pack
        # Existing clients require all three axes in a country pack. Independently
        # publish any supported partial country through the public catalogue.
        if {m["axisKey"] for m in group} == set(BUILDING):
            entries.append({"slug": slug, **pack["country"], "status": "baseline",
                            "verification": pack["verification"]["status"], "asOfDate": pack["asOfDate"],
                            "source": "publication"})
    output[Path("construction-regulations/manifest.json")] = {
        **{k: construction[k] for k in ("project", "schemaVersion", "lifecycleStages", "verificationLevels")},
        "updatedAt": updated, "countries": entries,
    }
    output[Path("catalog.json")] = {
        "coverage": "reviewed-steps-only", "checkedThrough": updated,
        "models": [{"slug": m["slug"], "country": m["country"]["iso3"], "axis": m["axisKey"],
                   "scope": m["oneLiner"], "workflow": m["process"]["purpose"],
                   "checkedOn": m["asOfDate"], "steps": len(m["process"]["nodes"]),
                   "transitions": len(m["process"]["edges"]), "diagramPath": f'boards/{m["slug"]}.svg',
                    "path": ("construction-regulations/" + m["countryKey"] if m["axis"] == "construction" else "institutions/" + m["slug"]) + ".json"}
                   for m in models],
    }
    return output


def sync_public_data(models, *, check):
    expected = expected_data(models)
    existing = {p.relative_to(PUBLIC) for p in PUBLIC.rglob("*.json")}
    extra = sorted(existing - expected.keys())
    if check and extra:
        raise ValueError("Unlisted public JSON: " + ", ".join(map(str, extra)))
    for name in extra:
        if name.parent not in (Path("institutions"), Path("construction-regulations")):
            raise ValueError(f"Unexpected file outside the generated model directories: {name}")
        (PUBLIC / name).unlink()
    for name, record in expected.items():
        path = PUBLIC / name
        content = dump(record)
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                raise ValueError(f"Stale public data: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")



def public_documents(models):
    def source_line(ref):
        label = f"{ref['publisher']} · {ref['edition']} · [{ref['article']}](<{ref['url']}>)"
        if ref.get("archiveUrl"):
            label += f" · [보관 사본](<{ref['archiveUrl']}>)"
        return label

    models = sorted(models, key=lambda m: (m["countryKey"], m["priority"]))
    docs = {}
    register = ["# 공개 제도 검수 대장", "", "공식 원문을 대조한 항목과 그 적용 범위다.", "",
                "| 국가·제도 | 확인 범위 | 항목 수 | 원문 대조일 |", "|---|---|---:|---|"]
    source_rows = {}
    corrections = ["# 공개 제도 정정 기록", ""]
    building = defaultdict(list)
    for model in models:
        url = "https://amnotyoung.github.io/overseas-procurement-100/model/" + model["slug"] + "/"
        nodes = model["process"]["nodes"]
        register.append(f"| [{model['name']}]({url}) | {model['oneLiner']} | {len(nodes)} | {model['asOfDate']} |")
        for src in model["verification"]["sources"]:
            source_rows[src["id"]] = f"- [{src['law']}](<{src['officialUrl']}>) · {src['publisher']} · {src['edition']} · 대조 {src['retrievedOn']}"
            if src.get("archiveUrl"):
                source_rows[src["id"]] += f" · [동일 판본 보관 사본](<{src['archiveUrl']}>)"
        if model["axis"] == "construction":
            lines = building[model["countryKey"]]
            if not lines:
                lines.extend([f"# {model['country']['name']} 건축 제도", ""])
            lines.extend([f"## {model['name']}", "", model["oneLiner"], "", f"원문 대조일 {model['asOfDate']}", ""])
            for n in nodes:
                lines.extend([f"### {n['name']}", "", f"{n['actor']} · {n['action']}", "",
                              " / ".join(source_line(b) for b in n["legal_basis"]), ""])
        for n in nodes:
            if n.get("correction"):
                corrections.extend([f"## {model['name']} · {n['name']}", "", n["correction"], "",
                                    " / ".join(source_line(b) for b in n["legal_basis"]), ""])
    docs[Path("country-review-register.md")] = "\n".join(register) + "\n"
    docs[Path("verification-log.md")] = "\n".join(["# 공개 근거 원문", "", *source_rows.values(), ""])
    docs[Path("errata.md")] = "\n".join(corrections)
    for slug, lines in building.items():
        docs[Path("construction-regulations") / (slug + ".md")] = "\n".join(lines)
    return docs


def sync_public_docs(models, *, check):
    docs = public_documents(models)
    root = ROOT / "docs"
    extras = set(p.relative_to(root) for p in (root / "construction-regulations").glob("*.md")) - docs.keys()
    if check and extras:
        raise ValueError(f"Unlisted public briefs: {sorted(extras)}")
    for path in extras:
        (root / path).unlink()
    for name, text in docs.items():
        path = root / name
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                raise ValueError(f"Stale public document: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    by_slug = {m["slug"]: m for m in models}
    rows = ["# 조사 모델별 공개 여부", "",
            "공개 항목 수가 0이면 공식 원문과 문구를 대조한 공개 기록이 아직 없다. 원천의 과거 등급만으로 등재하지 않는다.",
            "", "| 조사 모델 | 처리 | 공개 항목 수 |", "|---|---|---:|"]
    for slug in sorted(identities()):
        model = by_slug.get(slug)
        count = len(model["process"]["nodes"]) if model else 0
        rows.append(f"| {slug} | {'확인 범위 공개' if count else '미등재'} | {count} |")
    coverage_path = ROOT / "research" / "publication-status.md"
    text = "\n".join(rows) + "\n"
    if check:
        if not coverage_path.is_file() or coverage_path.read_text(encoding="utf-8") != text:
            raise ValueError("Stale research publication-status.md")
    else:
        coverage_path.write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--review-hash", metavar="MODEL_SLUG", help="print the fingerprint of one reviewed proposal without registering it")
    args = parser.parse_args()
    if args.review_hash:
        matches = [model for model in proposals() if model["slug"] == args.review_hash]
        if len(matches) != 1:
            parser.error("expected exactly one matching proposal")
        print(review_hash(matches[0], read(REGISTER / "sources.json")))
        return
    models = reviewed_catalog()
    sync_public_data(models, check=args.check)
    sync_public_docs(models, check=args.check)
    print(f"공개 원문 대조: {len(models)}개 모델, {sum(len(m['process']['nodes']) for m in models)}개 항목")


if __name__ == "__main__":
    main()
