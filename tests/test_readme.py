"""An actual documentation check with controlled errors, separate from adoption metrics."""

import unittest

from examples.check_readme import ARTICLE, inspect_article, plan_for


class Maintainer(unittest.TestCase):
    def test_current_article_and_two_deliberate_errors(self):
        source = ARTICLE.read_text(encoding="utf-8")
        results = inspect_article(source)
        self.assertEqual(results, dict(checked=12, review=0, unknown=0, affected=[], changed_keys=0))
        altered = source.replace("165 to 167", "165 to 168").replace("| 884,546 |", "| 884,547 |")
        data = inspect_article(altered)
        self.assertEqual((data["changed_keys"], data["review"]), (0, 2))
        found = {i["claim"] for i in data["affected"]}
        self.assertEqual(found, {"release47-position", "release47-table-BT"})
        for impact in data["affected"]:
            self.assertEqual(impact["state"], "review_required")
            line = int(impact["output"].split("#L")[-1])
            self.assertTrue(any(v in altered.splitlines()[line - 1] for v in ("168", "884,547")))

    def test_binding_breakage_fails_instead_of_passing_zero_assertions(self):
        source = ARTICLE.read_text(encoding="utf-8")
        for altered in [
            source.replace("165 to 167", "one paragraph"),
            source.replace("| BT (", "| RE ("),
            source.replace("Edition 45 |", "Edition 46 |"),
            source + source,
            "",
        ]:
            with self.assertRaises(ValueError):
                plan_for(altered)
