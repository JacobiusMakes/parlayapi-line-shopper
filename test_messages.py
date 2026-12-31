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
    def test_stops_on_shared_refusals_in_both_output_modes(self):
        private = "fixture-key https://invoice.example.invalid/unique"
        credit = {"error": "OUT_OF_USAGE_CREDITS", "credits_reset_at": "2027-02-01T00:00:00Z"}
        for status, detail, expected in (
            (401, "auth", "PARLAY_API_KEY"),
            (402, "billing", "/dashboard/billing"),
            (403, {"error": "BILLING_PAST_DUE_SUSPENDED"}, "/dashboard/billing"),
            (403, dict(credit, payment_failed=True, invoice_url=private), "/dashboard/billing"),
            (403, credit, "2027-02-01 00:00 UTC"),
            (403, {"error": "CREDIT_LIMIT_REACHED"}, "cli_credit_review"),
            (403, "other", "access"),
            (429, dict(credit, payment_failed=True), "429 rate limit"),
        ):
            for options in ([], ["--json"]):
                with self.subTest(status=status, expected=expected, options=options):
                    payload = {"detail": detail, "message": private}
                    if isinstance(detail, dict):
                        payload["detail"] = dict(detail, message=private)
                    code, out, err, transport = run(["lakers", "--live"] + options, refusing(status, payload))
                    self.assertEqual((code, transport.call_count), (3, 1))
                    self.assertIn(expected, err)
                    self.assertNotIn("invoice.example", out + err)
                    self.assertNotIn("fixture-key", out + err)
                    if expected not in ("cli_credit_review", "2027-02-01 00:00 UTC"):
                        self.assertNotIn("/pricing", err)
                    if options:
                        self.assertEqual(json.loads(out)["failed_sports"], app.TEAM_SEARCH_SPORTS)
                        self.assertEqual(json.loads(out)["games"], [])
                    else:
                        self.assertIn(", ".join(app.TEAM_SEARCH_SPORTS), out)

    def test_private_or_malformed_fields_are_never_replayed(self):
        for body in (b"<b>fixture-key</b>", b'["fixture-key"]', b"[" * 1800,
                     b'{"error":"OUT_OF_USAGE_CREDITS","credits_reset_at":"fixture-key"}'):
            def refused(request, **kwargs):
                raise urllib.error.HTTPError(request.full_url, 403, "fixture-key", {}, io.BytesIO(body))
            code, out, err, calls = run(["lakers", "--live", "--json"], refused)
            self.assertEqual((code, calls.call_count), (3, 1))
            self.assertNotIn("fixture-key", out + err)

    def test_rate_limit_after_match_keeps_match_and_skips_other_sports(self):
        for wait, text in [("31", "31 seconds"), ("fixture-key", "Retry-After")]:
            def limited(request, **kwargs):
                if "basketball_nba" in request.full_url:
                    return io.BytesIO(json.dumps(app.example_games("basketball_nba")).encode())
                raise urllib.error.HTTPError(request.full_url, 429, "limit", {"Retry-After": wait},
                                             io.BytesIO(b"fixture-key"))
            code, out, err, calls = run(["comets", "--live", "--json"], limited)
            self.assertEqual((code, calls.call_count), (3, 2))
            self.assertIn(text, err)
            self.assertNotIn("fixture-key", out + err)
            report = json.loads(out)
            self.assertEqual(len(report["games"]), 1)
            self.assertEqual(report["failed_sports"], app.TEAM_SEARCH_SPORTS[1:])

    def test_localized_failures_still_check_later_sports(self):
        for status in (400, 404, 503):
            code, out, err, calls = run(["lakers", "--json"], refusing(status, {"detail": "fixture-key"}))
            self.assertEqual((code, calls.call_count), (3, len(app.TEAM_SEARCH_SPORTS)))
            self.assertNotIn("fixture-key", out + err)
            self.assertIn("HTTP %s" % status, err)

    def test_team_scope_in_the_two_monthly_examples(self):
        for opts, calls, credits in [(["--sport", "nba"], 1, 900), ([], 6, 5400)]:
            def empty(request, **kwargs):
                self.assertIn("regions=us&markets=h2h&", request.full_url)
                return io.BytesIO(b"[]")
            code, _, _, transport = run(["Lakers", "--live"] + opts, empty)
            self.assertEqual(code, 1)
            self.assertEqual(transport.call_count, calls)
            self.assertEqual(transport.call_count * 30 * 30, credits)

    def test_a_sport_without_games_is_named(self):
        code, out, _, _ = run(["mlb"], lambda *a, **k: io.BytesIO(b"[]"))
        self.assertEqual(code, 1)
        self.assertIn("returned no games for: baseball_mlb", out)


if __name__ == "__main__":
    unittest.main()
