import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import line_shopper as app


def quote(book, extra):
    return {"key": book, "markets": [{"key": "h2h", "outcomes": [
        {"name": "Harbour FC", "price": 130},
        {"name": "Athletic Vale", "price": 210},
        *extra,
    ]}]}


def match(*books):
    return {"sport_key": "soccer_epl", "home_team": "Harbour FC",
            "away_team": "Athletic Vale", "bookmakers": list(books)}


draw = {"name": "Draw", "price": 240}
tie = {"name": "Tie", "price": 250}


class SavedSoccerTests(unittest.TestCase):
    def run_file(self, event, flags=()):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "match.json"
            path.write_text(json.dumps(event))
            with patch.object(app, "fetch_odds") as fetch, \
                    patch.dict(app.os.environ, {"PARLAY_API_KEY": "unused-test-value"}), \
                    contextlib.redirect_stdout(io.StringIO()) as output, \
                    contextlib.redirect_stderr(io.StringIO()):
                code = app.main(["--input", str(path), *flags])
            fetch.assert_not_called()
            return code, output.getvalue()

    def test_partial_books_cannot_outvote_two_complete_books(self):
        books = [quote(key, []) for key in ("one", "two", "three")]
        books.extend([quote("North", [draw]), quote("South", [tie])])
        code, output = self.run_file(match(*books), ["--json"])
        self.assertEqual(code, 0)
        report = json.loads(output)
        self.assertEqual(report["mode"], "file")
        market = report["games"][0]["markets"]["h2h"]
        self.assertEqual(set(market["holds"]), {"North", "South"})
        self.assertAlmostEqual(market["holds"]["North"], 1/2.3 + 1/3.1 + 1/3.4 - 1)
        selected = {row["name"]: row["best"] for row in market["outcomes"]}
        self.assertEqual(selected["Draw"], {"book": "South", "price": 250})

    def test_incomplete_duplicate_and_unsupported_shapes(self):
        for extras in ([], [draw, tie], [draw, draw], [{"name": "Draw", "price": None}],
                       [{"name": "Draw", "price": 250, "point": 0}],
                       [{"name": "Other", "price": 250}]):
            with self.subTest(extras=extras):
                code, output = self.run_file(match(quote("A", extras), quote("B", extras)), ["--json"])
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(output)["games"], [])

    def test_one_complete_book_and_filters(self):
        code, output = self.run_file(match(quote("North", [draw]), quote("South", [])))
        self.assertEqual(code, 1)
        self.assertIn("two distinct books", output)
        complete = match(quote("North", [draw]), quote("South", [draw]))
        self.assertEqual(self.run_file(complete, ["--books", "north,south"])[0], 0)
        self.assertEqual(self.run_file(complete, ["--books", "north"])[0], 1)
        self.assertEqual(self.run_file(match(quote("North", [draw]), quote("north", [draw])))[0], 1)

    def test_invalid_file_is_separate_from_zero_matches(self):
        for event in ([], {}, {"sport_key": ""}, {"sport_key": "soccer_epl"}):
            code, output = self.run_file(event, ["--json"])
            self.assertEqual(code, 3)
            self.assertIn("error", json.loads(output))

    def test_cli_uses_requested_sport_if_response_omits_sport_key(self):
        event = match(quote("North", []), quote("South", []))
        del event["sport_key"]
        with patch.object(app, "fetch_odds", return_value=[event]) as fetch, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(app.main(["epl", "--sandbox", "--json"]), 1)
        self.assertEqual(json.loads(output.getvalue())["games"], [])
        fetch.assert_called_once()

    def test_start_time_in_text(self):
        event = match(quote("North", [draw]), quote("South", [draw]))
        for start, display in [(None, "start time unavailable"), ("bad", "start time unavailable"),
                               ("2026-12-05T18:30:00", "start time unavailable"),
                               ("2026-12-05T19:30:00+01:00", "2026-12-05 18:30 UTC")]:
            code, output = self.run_file(dict(event, commence_time=start))
            self.assertEqual(code, 0)
            self.assertIn(display, output)
            self.assertNotIn("synthetic sandbox", output)


if __name__ == "__main__":
    unittest.main()
