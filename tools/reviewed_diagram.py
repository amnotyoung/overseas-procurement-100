"""Build the public SVG downloads with the repository's Korea 100 gov renderer."""
import argparse
import json
from pathlib import Path
import subprocess


def studio_diagrams(models):
    records = [{key: model[key] for key in ("slug", "name", "oneLiner", "publication", "process")}
               for model in models]
    command = Path(__file__).with_name("render_public_boards.mjs")
    result = subprocess.run(["node", str(command)], input=json.dumps(records, ensure_ascii=False),
                            text=True, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout)


def svg_diagram(model):
    return studio_diagrams([model])[model["slug"]]


def write_boards(models, directory, *, shard=0, count=1):
    ordered = sorted(models, key=lambda model: model["slug"])
    rendered = studio_diagrams(ordered[shard::count])
    save_boards(directory, rendered, keep=(model["slug"] for model in ordered))
    return rendered


def save_boards(directory, rendered, *, keep=None):
    directory.mkdir(parents=True, exist_ok=True)
    names = {slug + ".svg" for slug in (rendered if keep is None else keep)}
    for path in directory.glob("*.svg"):
        if path.name not in names:
            path.unlink(missing_ok=True)
    for slug, svg in rendered.items():
        (directory / (slug + ".svg")).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    from publication import ROOT, reviewed_catalog, sync_public_data

    parser = argparse.ArgumentParser()
    parser.add_argument("--shard", default="0/1")
    index, total = map(int, parser.parse_args().shard.split("/"))
    if not 0 <= index < total:
        parser.error("--shard requires a zero-based INDEX/COUNT")
    models = reviewed_catalog()
    sync_public_data(models, check=True)
    result = write_boards(models, ROOT / "site" / "boards", shard=index, count=total)
    print(f"공개 Korea 100 세로판 {len(result)}개 생성")
