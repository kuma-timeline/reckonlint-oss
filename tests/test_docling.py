import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reckonlint import Problem, results, run, trace, verify

from .cases import RESULT, SAME, SCOPE

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "docling"


class StructuredInput(unittest.TestCase):
    def test_notes_follow_their_tables(self):
        with TemporaryDirectory() as work:
            rep = run(EXAMPLE / "plan.json", work, batch=1)
            self.assertEqual(rep["states"], {SCOPE: 2, RESULT: 1, SAME: 1})
            rows = {x["id"]: x for x in results(work, rep["job"])}
            self.assertEqual(rows["delivery-b"]["state"], SAME)
            self.assertEqual(rows["delivery-a"]["state"], SCOPE)
            self.assertEqual(rows["deliveries"]["after"]["value"], "730")
            self.assertEqual(rows["note"]["after"]["value"], "受注済みの未納車分も含む")
            first = next(t for t in trace(work, rep["job"], "delivery-b") if t["kind"] == "record")
            loc = json.loads(first["location"])
            self.assertEqual(loc["items"][0]["ref"], "#/tables/1")
            self.assertEqual(loc["items"][1]["page"], 2)
            self.assertEqual(loc["cells"]["台数"]["index"], 3)
            self.assertEqual(verify(work, rep["job"], rebuild=True)["claims_compared"], 4)

    def test_ambiguous_exports_require_remapping(self):
        for problem in ("link", "ref", "header", "page", "span", "coverage", "content"):
            with self.subTest(problem=problem), TemporaryDirectory() as d:
                p = Path(d)
                plan = json.loads((EXAMPLE / "plan.json").read_bytes())
                doc = json.loads((EXAMPLE / "new.json").read_bytes())
                table = doc["tables"][0]
                cells = table["data"]["table_cells"]
                if problem == "link":
                    table["footnotes"] = []
                if problem == "ref":
                    table["footnotes"][0]["$ref"] = "https://example.invalid/"
                if problem == "header":
                    cells[1]["text"] = "千台"
                if problem == "page":
                    table["prov"] = []
                if problem == "span":
                    cells[1]["row_span"] = 2
                if problem == "coverage":
                    cells[2]["start_col_offset_idx"] = 1
                if problem == "content":
                    doc["texts"][0]["text"] = ""
                (p / "new.json").write_text(json.dumps(doc))
                (p / "old.json").write_bytes((EXAMPLE / "old.json").read_bytes())
                with self.assertRaises(Problem):
                    run(plan, p / "work", root=p)
