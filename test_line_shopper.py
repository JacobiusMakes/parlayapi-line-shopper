import contextlib
import io
import json
import unittest
from unittest.mock import patch

import line_shopper as app


def book(name, first, second, points=(None, None), market="h2h", sides=("North", "South")):
    return {"key": name, "markets": [{"key": market, "outcomes": [
        {"name": side, "price": price, "point": point}
        for side, price, point in zip(sides, (first, second), points)
    ]}]}


def game(gid, books):
    return {"id": gid, "sport_key": "basketball_nba", "home_team": "North",
            "away_team": "South", "commence_time": "2030-01-01T12:00:00Z", "bookmakers": books}


class CommandTests(unittest.TestCase):
    def call(self, args, games):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(app, "fetch_odds", return_value=games) as fetch, \
                patch.dict(app.os.environ, {"PARLAY_API_KEY": ""}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = app.main(args)
        return code, out.getvalue(), fetch

    def setUp(self):
        self.even = game("even", [book("a", -110, -110), book("b", -110, -110)])
        self.varied = game("varied", [book("a", -110, -110), book("b", 110, -130)])

    def test_offline_example_with_configured_key(self):
        with patch.object(app, "fetch_odds") as transport, \
                patch.dict(app.os.environ, {"PARLAY_API_KEY": "unused-fixture-key"}):
            for args in (["--example"], ["--example", "--json", "--decimal"]):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(app.main(args), 0)
                if "--json" in args:
                    report = json.loads(out.getvalue())
                    self.assertEqual(report["mode"], "example")
                    game_row, = report["games"]
                    rows = game_row["markets"]["h2h"]["outcomes"]
                    best = {row["name"]: row["best"] for row in rows}
                    self.assertEqual(best["Comets"], {"book": "south", "price": 2.05})
                    self.assertEqual(best["Owls"]["book"], "north")
                    self.assertAlmostEqual(best["Owls"]["price"], 1 + 100 / 110)
                else:
                    self.assertIn("offline example", out.getvalue())
                    self.assertIn("3.4 percentage points", out.getvalue())
                    self.assertNotIn("per dollar staked", out.getvalue())
            transport.assert_not_called()

    def test_offline_example_filters_without_transport(self):
        for flags, code in [(["Comets"], 0), (["nfl"], 1), (["--books", "north"], 1)]:
            with self.subTest(flags=flags):
                status, out, fetch = self.call(["--example", "--json"] + flags, [])
                self.assertEqual(status, code)
                self.assertEqual(bool(json.loads(out)["games"]), code == 0)
                fetch.assert_not_called()
        for conflicting in (["--live"], ["--sandbox"], ["--regions", "uk"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(app, "fetch_odds") as fetch:
                app.main(["--example"] + conflicting)
            fetch.assert_not_called()

    def test_default_order_sort_limit_and_ties(self):
        cases = [([], ["even", "varied"]), (["--top", "1"], ["even"]),
                 (["--sort", "savings"], ["varied", "even"]),
                 (["--sort", "savings", "--top", "1"], ["varied"])]
        for flags, expected in cases:
            with self.subTest(flags=flags):
                code, out, _ = self.call(["nba", "--sandbox", "--json"] + flags, [self.even, self.varied])
                self.assertEqual(code, 0)
                self.assertNotIn("\x1b", out)
                self.assertEqual([g["id"] for g in json.loads(out)["games"]], expected)
        third = dict(self.even, id="third")
        code, out, _ = self.call(["nba","--json","--sort","savings"], [third,self.even])
        self.assertEqual([g["id"] for g in json.loads(out)["games"]], ["third","even"])

    def test_json_prices_holds_gaps_and_decimal(self):
        for flags, expected in [([], 110), (["--decimal"], 2.1)]:
            with self.subTest(flags=flags):
                code, out, _ = self.call(["nba", "--json"]+flags, [self.varied])
                self.assertEqual(code, 0)
                report = json.loads(out)
                self.assertEqual(report["mode"], "sandbox")
                m = report["games"][0]["markets"]["h2h"]
                north, south = m["outcomes"]
                self.assertEqual(north["name"], "North")
                self.assertEqual(north["best"], {"book": "b", "price": expected})
                self.assertEqual(north["cents_gap"], 20)
                self.assertEqual(south["worst"]["book"], "b")
                self.assertAlmostEqual(m["holds"]["a"], 2 * 110/210-1)
                self.assertAlmostEqual(m["shopped_hold"], 1/2.1+110/210-1)
                self.assertEqual(set(north["prices"]), {"a", "b"})

    def test_scope_aliases_team_book_market_and_empty_document(self):
        code, out, fetch = self.call(["north","--sport","nba","--markets","h2h","--books","a,b","--json"],[self.varied])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out)["games"][0]["id"],"varied")
        self.assertEqual(fetch.call_args.args[0],"basketball_nba")
        for args in (["no such team","--sport","nba","--json"],["nba","--books","a","--json"],["nba","--markets","totals","--json"]):
            code, out, _ = self.call(args,[self.varied])
            self.assertEqual(code,1)
            self.assertEqual(json.loads(out)["games"],[])

    def test_aliases_without_a_request(self):
        code, out, fetch = self.call(["--list-aliases"],[])
        self.assertEqual(code,0)
        fetch.assert_not_called()
        self.assertEqual(dict(line.split() for line in out.splitlines()),app.SPORT_ALIASES)

    def test_positive_top_and_required_query(self):
        for args in (["nba","--top","0"], ["nba","--top","-2"],[]):
            with self.subTest(args=args), self.assertRaises(SystemExit) as e:
                self.call(args,[])
            self.assertEqual(e.exception.code,2)

    def test_only_displayed_games_contribute_to_summary(self):
        _, out, _ = self.call(["nba","--top","1"], [self.even,self.varied])
        self.assertIn("Across 1 matched market(s) in 1 game(s)",out)
        self.assertIn("mean overround gap 0.0 percentage points",out)
        self.assertEqual(out.count("South @ North"),1)

    def test_short_or_invalid_markets_do_not_acquire_a_rank(self):
        for price in (None, "nan", "inf", True):
            narrow = game("bad", [book("a",120,price),book("b",125,price)])
            with self.subTest(price=price):
                self.assertIsNone(app.shop_market(narrow,"h2h",None))
        wrong = game("wrong", [book("a",-110,-110,sides=("North","Else")),book("b",-120,100,sides=("North","Else"))])
        self.assertIsNone(app.shop_market(wrong,"h2h",None))

    def test_tennis_board_accepts_tour_keys_only_for_tennis(self):
        board = [dict(game("t1", []), sport_key="tennis_other")]
        app.validate_board(board, "tennis")
        with self.assertRaises(app.ApiError):
            app.validate_board(board, "basketball_nba")

    def test_unusable_board_is_distinct_from_completed_empty_search(self):
        for board in (None, {"error": "oops"}, [None], [{"bookmakers": []}],
                      [dict(self.even, sport_key="icehockey_nhl")],
                      [game("x", [None])], [game("x", [{"key": "a", "markets": [None]}])]):
            with self.subTest(board=board):
                code, out, fetch = self.call(["nba", "--json", "--sandbox"], board)
                self.assertEqual(code, 3)
                report = json.loads(out)
                self.assertEqual(report["failed_sports"], ["basketball_nba"])
                self.assertEqual(report["games"], [])
                fetch.assert_called_once()
        code, out, _ = self.call(["nba", "--json", "--sandbox"], [])
        self.assertEqual(code, 1)
        self.assertNotIn("failed_sports", json.loads(out))

    def test_partial_search_preserves_results_and_signals_failure(self):
        for json_mode in (True, False):
            with patch.object(app, "TEAM_SEARCH_SPORTS", ["basketball_nba", "icehockey_nhl"]), \
                    patch.object(app, "fetch_odds", side_effect=[[self.even], app.ApiError("HTTP 429")]) as fetch, \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                code = app.main(["north", "--sandbox"] + (["--json"] if json_mode else []))
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(code, 3)
            if json_mode:
                report = json.loads(out.getvalue())
                self.assertEqual(report["failed_sports"], ["icehockey_nhl"])
                self.assertEqual([g["id"] for g in report["games"]], ["even"])
            else:
                self.assertIn("Incomplete search", out.getvalue())
                self.assertIn("South @ North", out.getvalue())

    def test_response_read_failures_are_not_reported_as_no_matches(self):
        for fixture in ({"return_value": io.BytesIO(b"<html>")},
                        {"return_value": io.BytesIO(b"\xff")},
                        {"side_effect": TimeoutError()},
                        {"side_effect": app.http.client.IncompleteRead(b"[]", 10)}):
            with patch.object(app.urllib.request, "urlopen", **fixture) as transport, \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                code = app.main(["nba", "--sandbox", "--json"])
                self.assertEqual(code, 3)
                self.assertEqual(json.loads(out.getvalue())["failed_sports"], ["basketball_nba"])
                transport.assert_called_once()

    def test_unsupported_markets_stop_before_transport(self):
        with patch.object(app, "fetch_odds") as fetch, contextlib.redirect_stderr(io.StringIO()):
            for markets in ("", "h2h,player_points"):
                with self.subTest(markets=markets), self.assertRaises(SystemExit) as error:
                    app.main(["nba", "--markets", markets, "--sandbox", "--json"])
                self.assertEqual(error.exception.code, 2)
            fetch.assert_not_called()
        self.assertFalse(app.comparable_outcomes(
            self.varied, "player_points", {("Over", 18.5): -110, ("Under", 18.5): -110}
        ))

    def test_same_line_uses_distinct_books(self):
        bs = [book("a", -110,-110,(-2,2),"spreads"),book("a",-110,-110,(-2,2),"spreads"),
              book("b",-110,-110,(-3,3),"spreads"),book("c",-115,105,(-3,3),"spreads")]
        m=app.shop_market(game("s",bs),"spreads",None)
        self.assertEqual(list(m["rows"]),["b","c"])
        self.assertEqual(m["skipped_books"],["a"])
        for b in bs:
            b["markets"][0]["outcomes"][1]["point"] += 1
        self.assertIsNone(app.shop_market(game("s",bs),"spreads",None))

    def test_repeated_book_with_conflicting_prices_is_not_two_quotes(self):
        obj=game("x",[book("a",-110,-110),book("a",115,-125),book("b",-110,-110)])
        self.assertIsNone(app.shop_market(obj,"h2h",None))


if __name__ == "__main__":
    unittest.main()
