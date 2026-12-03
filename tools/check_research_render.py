"""Exercise the original full-corpus rendering and board gates outside the public outputs."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_site import build_research_site
from check_construction_site import check_research as check_buildings
from check_procurement_site import check_research as check_procurement


def main():
    with TemporaryDirectory(prefix="procurement-research-qa-") as folder:
        site = Path(folder) / "site"
        dist = Path(folder) / "dist"
        with redirect_stdout(io.StringIO()):
            if build_research_site(site, dist):
                raise ValueError("Research build failed")
        subprocess.run(["node", str(Path(__file__).with_name("build_construction_boards.mjs")),
                        "--research-output", str(site / "boards")], check=True)
        if check_buildings(site, dist):
            raise ValueError("Construction research render failed")
        check_procurement(site)


if __name__ == "__main__":
    main()
