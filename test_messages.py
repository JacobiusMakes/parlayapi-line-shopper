import contextlib
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

import line_shopper as app


def refusing(status, payload):
    def opener(request, **_kwargs):
        raise urllib.error.HTTPError(request.full_url, status, "refused", {},
                                     io.BytesIO(json.dumps(payload).encode()))
    return opener


def run(args, opener):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(app.urllib.request, "urlopen", side_effect=opener) as transport, \
            patch.dict(app.os.environ, {"PARLAY_API_KEY": "fixture-key"}), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = app.main(args)
    return code, out.getvalue(), err.getvalue(), transport


class MessageTests(unittest.TestCase):
    def test_out_of_credits_says_so_and_stops_the_team_search(self):
        body = {"detail": {"error": "OUT_OF_USAGE_CREDITS",
                           "message": "Monthly credit limit reached. " + "x" * 300 + " END"}}
        code, out, err, transport = run(["lakers"], refusing(403, body))
        self.assertEqual(code, 3)
        self.assertEqual(transport.call_count, 1)
        self.assertIn("Monthly credit limit reached", err)
        self.assertIn(" END", err)
        self.assertNotIn("fixture-key", out + err)
        self.assertIn(", ".join(app.TEAM_SEARCH_SPORTS), out)

    def test_other_refusals_keep_searching(self):
        code, _, err, transport = run(["lakers"], refusing(429, {"detail": "slow down"}))
        self.assertEqual(code, 3)
        self.assertEqual(transport.call_count, len(app.TEAM_SEARCH_SPORTS))
        self.assertIn("429 rate limit", err)

    def test_a_sport_without_games_is_named(self):
        code, out, _, _ = run(["mlb"], lambda *a, **k: io.BytesIO(b"[]"))
        self.assertEqual(code, 1)
        self.assertIn("returned no games for: baseball_mlb", out)


if __name__ == "__main__":
    unittest.main()
