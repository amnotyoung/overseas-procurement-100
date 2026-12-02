from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import publication as pub
from build_site import reviewed_detail
from check_public_site import check_detail, check_diagram
from reviewed_diagram import svg_diagram


class PublicationBoundary(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.reg = Path(self.temp.name) / "publication"
        (self.reg / "models").mkdir(parents=True)
        self.entry = {"slug": "koica-oda-project-pipeline", "name": "Test model", "scope": "Reviewed scope",
                      "checkedOn": "2026-12-02", "steps": [{"id": "P01", "name": "First", "actor": "Agency",
                      "action": "Reviewed action", "references": [{"source": "rule", "locator": "Article 1"}]}]}
        self.sources = {"rule": {"title": "Test rule", "publisher": "Agency", "kind": "law", "edition": "Test edition",
                        "url": "https://example.org/rule", "statusUrl": "https://example.org/editions",
                        "checkedOn": "2026-12-02", "country": "KOR", "sha256": "a" * 64}}
        self.write("withdrawals.json", [])
        self.save_review()
        self.addCleanup(patch.stopall)
        patch.object(pub, "REGISTER", self.reg).start()

    def write(self, rel, value):
        (self.reg / rel).write_text(json.dumps(value, ensure_ascii=False))

    def save_review(self):
        self.write("sources.json", self.sources)
        self.write("models/test.json", [self.entry])
        self.write("reviews.json", {self.entry["slug"]: pub.review_hash(self.entry, self.sources)})

    def test_only_reviewed_steps_reach_public_data(self):
        models = pub.reviewed_catalog()
        self.assertEqual(len(models), 1)
        data = pub.expected_data(models)
        self.assertEqual(list(data[Path("manifest.json")]["countries"][0]["institutions"]), ["pipeline"])
        self.assertFalse(any("vietnam" in str(p) for p in data))
        self.assertEqual(models[0]["process"]["edges"], [])

    def test_unreviewed_wording_source_or_scope_fails(self):
        for field in ("scope", "action", "edition"):
            with self.subTest(field=field):
                self.save_review()
                entry, sources = deepcopy(self.entry), deepcopy(self.sources)
                if field == "scope":
                    entry["scope"] += " 모든 사업"
                elif field == "action":
                    entry["steps"][0]["action"] += " 미대조 진술"
                else:
                    next(iter(sources.values()))["edition"] += " 개정판"
                self.write("models/test.json", [entry])
                self.write("sources.json", sources)
                with self.assertRaisesRegex(ValueError, "reviewed edition"):
                    pub.reviewed_catalog()

    def test_missing_reference_and_wrong_jurisdiction_fail_even_when_fingerprinted(self):
        old = deepcopy(self.entry["steps"][0]["references"])
        self.entry["steps"][0]["references"] = []
        self.save_review()
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            pub.reviewed_catalog()
        self.entry["steps"][0]["references"] = old
        next(iter(self.sources.values()))["country"] = "VNM"
        self.save_review()
        with self.assertRaisesRegex(ValueError, "jurisdiction"):
            pub.reviewed_catalog()

    def test_withdrawal_removes_raw_files_and_empty_model(self):
        out = Path(self.temp.name) / "data"
        with patch.object(pub, "PUBLIC", out):
            initial = pub.reviewed_catalog()
            pub.sync_public_data(initial, check=False)
            raw = out / "institutions" / (self.entry["slug"] + ".json")
            self.assertTrue(raw.is_file())
            source = next(iter(self.sources.values()))
            self.write("withdrawals.json", [{"sha256": source["sha256"], "effectiveOn": "2026-12-03",
                       "reason": "Test replacement", "officialUrl": source["statusUrl"], "locator": "Test article"}])
            self.assertEqual(len(pub.reviewed_catalog(as_of=date(2026, 12, 2))), 1)
            current = pub.reviewed_catalog(as_of=date(2026, 12, 3))
            self.assertEqual(current, [])
            with self.assertRaisesRegex(ValueError, "Unlisted public JSON"):
                pub.sync_public_data(current, check=True)
            pub.sync_public_data(current, check=False)
            self.assertFalse(raw.exists())
            self.assertEqual(pub.read(out / "manifest.json")["countries"], [])

    def test_extra_claim_disallowed_by_render_check(self):
        models = pub.reviewed_catalog()
        page = reviewed_detail(models[0], models)
        check_detail(page, models[0])
        injected = page.replace("</h3>", "</h3><p>원문에 없는 기한</p>", 1)
        with self.assertRaisesRegex(ValueError, "wording differs"):
            check_detail(injected, models[0])
        with self.assertRaisesRegex(ValueError, "outside the reviewed wording"):
            check_detail(page.replace("</main>", "<p>미확인 추가 조건</p></main>"), models[0])

    def test_partial_withdrawal_keeps_only_independently_supported_steps(self):
        self.sources["other-rule"] = dict(self.sources["rule"], sha256="b" * 64, title="Second rule")
        self.entry["steps"].append({"id": "P07", "name": "Second", "actor": "Agency", "action": "Another action",
                                    "references": [{"source": "other-rule", "locator": "Article 2"}]})
        self.save_review()
        source = self.sources["other-rule"]
        self.write("withdrawals.json", [{"sha256": source["sha256"], "effectiveOn": "2026-12-02",
                   "reason": "Test", "officialUrl": source["statusUrl"], "locator": "Test article"}])
        remaining = pub.reviewed_catalog()[0]["process"]
        self.assertEqual([n["id"] for n in remaining["nodes"]], ["P01"])
        self.assertEqual(remaining["edges"], [])

    def test_guide_fragment_must_occur_on_exact_country_pdf_page(self):
        manifest = pub.read(pub.RESEARCH / "manifest.json")
        country = next(c for c in manifest["countries"] if c["slug"] == "ghana")
        key = country["sourceDocument"]
        original = next(s for s in manifest["sourceDocuments"] if s["id"] == key)
        self.sources = {key: dict(self.sources["rule"], kind="edition", country="KOICA",
                                  path=original["path"], sha256=original["sha256"])}
        self.entry["slug"] = "ghana-oda-project-pipeline"
        page = int(country["pdfPages"].split("-")[0])
        self.entry["steps"][0]["references"] = [{"source": key, "locator": f"PDF {page}면", "page": page,
            "witness": "가나 원본 자료집에 존재하지 않는 절차입니다."}]
        self.save_review()
        with self.assertRaisesRegex(ValueError, "absent on cited original PDF page"):
            pub.reviewed_catalog()

    def test_single_step_has_a_diagram_without_a_timeline(self):
        model = pub.reviewed_catalog()[0]
        svg = svg_diagram(model)
        check_diagram(svg, model)
        self.assertIn('data-actor-step="P01"', svg)
        self.assertIn('data-diagram-node="P01"', svg)
        self.assertNotIn('marker-end=', svg)
        page = reviewed_detail(model, [model], standalone=True)
        check_detail(page, model, standalone=True)
        with self.assertRaisesRegex(ValueError, "inline diagram"):
            check_detail(page.replace(svg, ""), model, standalone=True)

    def test_transition_requires_reviewed_endpoints_and_the_exact_source_locator(self):
        second = dict(self.entry["steps"][0], id="P02", name="Second")
        self.entry["steps"].append(second)
        edge = {"source": "P01", "target": "P02", "label": "After filing", "checkedOn": "2026-12-02",
                "basis": {"step": "P02", "source": "rule", "locator": "Article 1"}}
        self.entry["transitions"] = [edge]
        self.write("models/test.json", [self.entry])
        with self.assertRaisesRegex(ValueError, "reviewed edition"):
            pub.reviewed_catalog()
        self.save_review()
        model = pub.reviewed_catalog()[0]
        svg = svg_diagram(model)
        check_diagram(svg, model)
        self.assertEqual(svg.count('marker-end='), 1)
        with self.assertRaisesRegex(ValueError, "endpoints"):
            check_diagram(svg.replace('data-target="P02"', 'data-target="P01"'), model)
        edge["basis"]["locator"] = "Article 99"
        self.save_review()
        with self.assertRaisesRegex(ValueError, "missing reviewed transition evidence"):
            pub.reviewed_catalog()
        edge["target"] = "P03"
        self.save_review()
        with self.assertRaisesRegex(ValueError, "invalid or duplicate transition"):
            pub.reviewed_catalog()

    def test_withdrawn_middle_step_does_not_create_a_shortcut(self):
        original = self.entry["steps"][0]
        self.sources["withdrawn"] = dict(self.sources["rule"], sha256="b" * 64)
        self.entry["steps"] += [
            dict(original, id="P02", references=[{"source": "withdrawn", "locator": "Article 2"}]),
            dict(original, id="P03"),
        ]
        self.entry["transitions"] = [
            {"source": "P01", "target": "P02", "label": "After filing", "checkedOn": "2026-12-02",
             "basis": {"step": "P01", "source": "rule", "locator": "Article 1"}},
            {"source": "P02", "target": "P03", "label": "After review", "checkedOn": "2026-12-02",
             "basis": {"step": "P03", "source": "rule", "locator": "Article 1"}},
        ]
        self.save_review()
        self.write("withdrawals.json", [{"sha256": "b" * 64, "effectiveOn": "2026-12-02", "reason": "Test",
                   "officialUrl": self.sources["rule"]["url"], "locator": "Test article"}])
        model = pub.reviewed_catalog()[0]
        self.assertEqual([n["id"] for n in model["process"]["nodes"]], ["P01", "P03"])
        self.assertEqual(model["process"]["edges"], [])
        check_diagram(svg_diagram(model), model)
