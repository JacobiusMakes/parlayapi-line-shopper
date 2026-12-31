#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""line_shopper.py: compare sportsbooks' prices on the same bet.

Given a team or a sport, prints each book's current price per outcome,
flags the best and worst price, and compares quoted market overrounds.

Zero setup: with no API key it runs against the ParlayAPI sandbox
(synthetic data, no signup). Set PARLAY_API_KEY for live odds.

    uv run line_shopper.py --example
    uv run line_shopper.py nba
    uv run line_shopper.py "Lakers"
    PARLAY_API_KEY=... uv run line_shopper.py nfl --markets h2h,spreads

Built by the ParlayAPI team. https://parlay-api.com
MIT license.
"""

import argparse
import http.client
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import datetime, timezone

BASE_URL = "https://parlay-api.com"

SPORT_ALIASES = {
    "nba": "basketball_nba",
    "wnba": "basketball_wnba",
    "ncaab": "basketball_ncaab",
    "nfl": "americanfootball_nfl",
    "ncaaf": "americanfootball_ncaaf",
    "cfb": "americanfootball_ncaaf",
    "mlb": "baseball_mlb",
    "nhl": "icehockey_nhl",
    "epl": "soccer_epl",
    "premier-league": "soccer_epl",
    "laliga": "soccer_spain_la_liga",
    "bundesliga": "soccer_germany_bundesliga",
    "seriea": "soccer_italy_serie_a",
    "ligue1": "soccer_france_ligue_one",
    "mls": "soccer_usa_mls",
    "ucl": "soccer_uefa_champs_league",
    "europa": "soccer_uefa_europa_league",
    "tennis": "tennis",
    "mma": "mma_mixed_martial_arts",
    "ufc": "mma_mixed_martial_arts",
}

# Sports scanned when the query is a team name and --sport is not given.
TEAM_SEARCH_SPORTS = [
    "basketball_nba",
    "americanfootball_nfl",
    "baseball_mlb",
    "icehockey_nhl",
    "soccer_epl",
    "tennis",
]

MARKET_LABELS = {
    "h2h": "moneyline",
    "spreads": "spread",
    "totals": "total",
}

GREEN = "\033[32m"
RED = "\033[31m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"


# ---------------------------------------------------------------- odds math

def american_to_decimal(price):
    p = float(price)
    if not math.isfinite(p):
        raise ValueError("price must be finite")
    if p >= 100:
        return 1.0 + p / 100.0
    if p <= -100:
        return 1.0 + 100.0 / -p
    # Should not happen with oddsFormat=american, but stay safe.
    raise ValueError("not an American price: %r" % price)


def implied_prob(price):
    return 1.0 / american_to_decimal(price)


def cents_scale(price):
    """Linear 'cents' scale used by line shoppers.

    +100 and -100 are both 0. +145 is 45. -110 is -10. The gap between
    two prices on this scale is the familiar 'cents' difference:
    -105 vs -110 is 5 cents, +145 vs +100 is 45 cents.
    """
    p = float(price)
    return p - 100 if p > 0 else p + 100


def fmt_price(price, decimal=False):
    if decimal:
        return "%.2f" % american_to_decimal(price)
    p = int(round(float(price)))
    return "%+d" % p


# ---------------------------------------------------------------- API client

class ApiError(Exception):
    pass


class StopSearch(ApiError):
    """Do not spend further requests after an access or rate refusal."""


def error_from_response(status, body, retry_after=None):
    """Give the next step without echoing server text or private invoice URLs."""
    if status == 401:
        return StopSearch("401 unauthorized. Check that PARLAY_API_KEY is active.")
    if status == 429:
        delay = str(retry_after or "").strip()
        if 0 < len(delay) <= 9 and delay.isascii() and delay.isdigit():
            unit = "second" if int(delay) == 1 else "seconds"
            return StopSearch(f"429 rate limit. Wait at least {int(delay)} {unit} before retrying.")
        return StopSearch("429 rate limit. Pause requests and respect Retry-After before retrying.")

    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    detail = data.get("detail")
    fields = detail if isinstance(detail, dict) else data
    code = fields.get("error") or data.get("error")
    if (status == 402 or fields.get("payment_failed") or data.get("payment_failed")
            or fields.get("invoice_url") or data.get("invoice_url")
            or (isinstance(code, str) and code.startswith("BILLING_PAST_DUE"))):
        return StopSearch(f"HTTP {status}. Check billing privately at {BASE_URL}/dashboard/billing")
    if status == 403:
        if code in ("OUT_OF_USAGE_CREDITS", "CREDIT_LIMIT_REACHED", "INSUFFICIENT_CREDITS"):
            message = f"403. Insufficient credits for this request. Check usage at {BASE_URL}/dashboard."
            reset = fields.get("credits_reset_at")
            if isinstance(reset, str):
                try:
                    stamp = datetime.fromisoformat(reset.replace("Z", "+00:00"))
                    if stamp.tzinfo is not None:
                        message += f" Reset at {stamp.astimezone(timezone.utc):%Y-%m-%d %H:%M UTC}."
                except (ValueError, OverflowError):
                    pass
            return StopSearch(
                message + " Wait for reset, narrow the request, or compare plans at "
                + BASE_URL + "/pricing?utm_source=line_shopper&utm_medium=cli&utm_campaign=cli_credit_review"
            )
        return StopSearch("403 access refused. Check your account and the requested market.")
    return ApiError(f"HTTP {status} from the odds API.")


def api_get(path, params, api_key=None):
    url = BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "User-Agent": "parlayapi-line-shopper/1.1.1",
        "Accept": "application/json",
    })
    if api_key:
        req.add_header("X-API-Key", api_key)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = b""
        try:
            with e:
                body = e.read(2000)
        except Exception:
            pass
        raise error_from_response(e.code, body, (e.headers or {}).get("Retry-After")) from e
    except urllib.error.URLError as e:
        raise ApiError("could not reach %s" % BASE_URL) from e
    except (OSError, http.client.HTTPException) as e:
        raise ApiError("could not read the complete response") from e
    except ValueError as e:
        raise ApiError("response was not valid JSON") from e


def fetch_odds(sport_key, markets, regions, live, api_key):
    prefix = "/v1/sports/" if live else "/v1/sandbox/sports/"
    params = {
        "regions": regions,
        "markets": markets,
        "oddsFormat": "american",
    }
    return api_get(prefix + sport_key + "/odds", params, api_key if live else None)


def validate_board(games, sport_key):
    """Only a successfully read event array can support an empty-search conclusion."""
    if not isinstance(games, list):
        raise ApiError("expected an event array")
    for game in games:
        if not isinstance(game, dict) or not isinstance(game.get("bookmakers"), list):
            raise ApiError("event is missing its bookmaker list")
        returned = game.get("sport_key")
        # the "tennis" board labels each game with its tour (tennis_atp, ...)
        tour = sport_key == "tennis" and isinstance(returned, str) and returned.startswith("tennis_")
        if returned is not None and returned != sport_key and not tour:
            raise ApiError("event sport does not match the requested sport")
        for side in ("home_team", "away_team"):
            if not isinstance(game.get(side), str) or not game[side].strip():
                raise ApiError("event is missing a team name")
        for book in game["bookmakers"]:
            if (not isinstance(book, dict) or not isinstance(book.get("key"), str)
                    or not isinstance(book.get("markets"), list)):
                raise ApiError("invalid bookmaker entry")
            for market in book["markets"]:
                if not isinstance(market, dict) or not isinstance(market.get("outcomes"), list):
                    raise ApiError("market is missing its outcome list")


# ---------------------------------------------------------------- shopping

def outcome_header(key):
    name, point = key
    if point is None:
        return name
    return "%s %+g" % (name, point) if name not in ("Over", "Under") else "%s %g" % (name, point)


def market_prices(market, soccer_moneyline=False):
    """An incomplete or ambiguous set of prices cannot determine a market hold."""
    prices = {}
    for outcome in market.get("outcomes", []):
        try:
            name = outcome["name"]
            if soccer_moneyline and name == "Tie":
                name = "Draw"
            point = outcome.get("point")
            if not isinstance(name, str) or not name.strip():
                return {}
            if point is not None and (type(point) not in (int, float) or not math.isfinite(point)):
                return {}
            key = (name, point)
            if key in prices:
                return {}
            price = float(outcome["price"])
            american_to_decimal(price)
        except (KeyError, TypeError, ValueError, OverflowError):
            return {}
        prices[key] = price
    return prices


def comparable_outcomes(game, market, prices):
    """Require both sides of a supported two-sided line, or a complete named team pair."""
    if len(prices) < 2:
        return False
    names = {name for name, point in prices}
    teams = {game.get("home_team"), game.get("away_team")}
    if market == "h2h":
        if (game.get("sport_key") or "").startswith("soccer_"):
            return (len(teams) == 2 and all(teams) and teams.isdisjoint({"Draw", "Tie"})
                    and set(prices) == {(name, None) for name in teams | {"Draw"}})
        return (all(teams) and len(teams) == 2 and teams <= names and
                names - teams <= {"Draw", "Tie"} and len(prices) <= 3 and
                all(point is None for name, point in prices))
    if market == "totals":
        return (len(prices) == 2 and names == {"Over", "Under"} and
                len({point for name, point in prices}) == 1 and
                all(point is not None for name, point in prices))
    if market == "spreads":
        return (all(teams) and len(teams) == 2 and len(prices) == 2 and names == teams and
                all(point is not None for name, point in prices) and
                sum(point for name, point in prices) == 0)
    return False


def shop_market(game, market_key, books_filter):
    """Collect per-book prices for one market of one game.

    Returns None if fewer than 2 books quote the market, else a dict with
    the ordered outcome keys, per-book price rows, best/worst per outcome,
    and hold numbers.
    """
    # Count distinct books per line. Repeated conflicting prices from the
    # same book cannot supply an unambiguous comparison for that line.
    quotes = {}
    seen_books = []
    conflicts = set()
    book_labels = {}
    soccer_moneyline = market_key == "h2h" and (game.get("sport_key") or "").startswith("soccer_")
    for bm in game.get("bookmakers", []):
        book = bm.get("key")
        if not book or (books_filter and book.lower() not in books_filter):
            continue
        book = book_labels.setdefault(book.lower(), book)
        for market in bm.get("markets", []):
            if market.get("key") != market_key:
                continue
            prices = market_prices(market, soccer_moneyline)
            if not comparable_outcomes(game, market_key, prices):
                continue
            signature = frozenset(prices)
            entries = quotes.setdefault(signature, {})
            identity = (book, signature)
            if identity in conflicts:
                continue
            if book in entries and entries[book] != prices:
                conflicts.add(identity)
                del entries[book]
                continue
            entries[book] = prices
            if book not in seen_books:
                seen_books.append(book)

    rows = max(quotes.values(), key=len, default={})
    if len(rows) < 2:
        return None
    outcomes = list(next(iter(rows.values())))
    skipped = [book for book in seen_books if book not in rows]

    best = {}
    worst = {}
    for ok in outcomes:
        ranked = sorted(rows.items(), key=lambda bp: american_to_decimal(bp[1][ok]))
        worst[ok] = ranked[0]
        best[ok] = ranked[-1]

    holds = OrderedDict()
    for book, prices in rows.items():
        holds[book] = sum(implied_prob(prices[ok]) for ok in outcomes) - 1.0
    shopped_hold = sum(implied_prob(best[ok][1][ok]) for ok in outcomes) - 1.0
    avg_hold = sum(holds.values()) / len(holds)
    worst_hold = max(holds.values())

    return {
        "outcomes": outcomes,
        "rows": rows,
        "best": best,
        "worst": worst,
        "holds": holds,
        "shopped_hold": shopped_hold,
        "avg_hold": avg_hold,
        "worst_hold": worst_hold,
        "skipped_books": skipped,
    }


# ---------------------------------------------------------------- rendering

def paint(text, color, use_color):
    return color + text + RESET if use_color else text


def render_market(market_key, shop, decimal, use_color, out):
    label = MARKET_LABELS.get(market_key, market_key)
    outcomes = shop["outcomes"]
    rows = shop["rows"]

    headers = [outcome_header(ok) for ok in outcomes]
    book_w = max([len("best line"), len("book")] + [len(b) for b in rows]) + 2
    col_ws = [max(len(h), 10) for h in headers]

    out.append("  %s (%s)" % (market_key, label))
    head = "  " + "book".ljust(book_w)
    head += "".join(h.rjust(w + 3) for h, w in zip(headers, col_ws))
    head += "hold".rjust(9)
    out.append(head)

    for book, prices in rows.items():
        line = "  " + book.ljust(book_w)
        for ok, w in zip(outcomes, col_ws):
            cell = fmt_price(prices[ok], decimal)
            best_p = shop["best"][ok][1][ok]
            worst_p = shop["worst"][ok][1][ok]
            if best_p != worst_p and prices[ok] == best_p:
                cell = paint(cell + " *", GREEN, use_color)
            elif best_p != worst_p and prices[ok] == worst_p:
                cell = paint(cell + " !", RED, use_color)
            else:
                cell = cell + "  "
            pad = w + 3 - len(fmt_price(prices[ok], decimal)) - 2
            line += " " * max(pad, 1) + cell
        line += ("%.1f%%" % (shop["holds"][book] * 100)).rjust(9)
        out.append(line)

    # Best-line row: what you get if you shop every outcome.
    line = "  " + paint("best line".ljust(book_w), BOLD, use_color)
    for ok, w in zip(outcomes, col_ws):
        cell = fmt_price(shop["best"][ok][1][ok], decimal)
        pad = w + 3 - len(cell) - 2
        line += " " * max(pad, 1) + paint(cell, BOLD, use_color) + "  "
    line += paint(("%.1f%%" % (shop["shopped_hold"] * 100)).rjust(9), BOLD, use_color)
    out.append(line)

    for ok in outcomes:
        bb, bp = shop["best"][ok]
        wb, wp = shop["worst"][ok]
        gap = cents_scale(bp[ok]) - cents_scale(wp[ok])
        if gap <= 0:
            continue
        out.append("    %s: %.0f cents between %s (%s) and %s (%s)" % (
            outcome_header(ok), gap,
            bb, fmt_price(bp[ok], decimal),
            wb, fmt_price(wp[ok], decimal)))

    saved_avg = savings_cents(shop)
    saved_worst = (shop["worst_hold"] - shop["shopped_hold"]) * 100
    out.append("    best-line overround: %.1f percentage points below the book average"
               " (%.1f below the highest)" % (saved_avg, saved_worst))
    if shop["skipped_books"]:
        out.append("    (different line, not compared: %s)" % ", ".join(shop["skipped_books"]))
    return saved_avg


def market_json(shop, decimal):
    def price(value):
        return american_to_decimal(value) if decimal else value

    def extreme(mapping, key):
        book, prices = mapping[key]
        return {"book": book, "price": price(prices[key])}

    outcomes = shop["outcomes"]
    # Keep the structured name and line to identify the compared outcome.
    return {
        "outcomes": [
            {"name": k[0], "point": k[1], "label": outcome_header(k),
             "prices": {book: price(row[k]) for book, row in shop["rows"].items()},
             "best": extreme(shop["best"], k), "worst": extreme(shop["worst"], k),
             "cents_gap": cents_scale(shop["best"][k][1][k]) - cents_scale(shop["worst"][k][1][k])}
            for k in outcomes
        ],
        "holds": shop["holds"],
        "shopped_hold": shop["shopped_hold"], "avg_hold": shop["avg_hold"],
        "worst_hold": shop["worst_hold"], "skipped_books": shop["skipped_books"],
    }


def savings_cents(shop):
    return (shop["avg_hold"] - shop["shopped_hold"]) * 100


def render_game(game, markets, decimal, use_color, out):
    when = "start time unavailable"
    try:
        start = datetime.fromisoformat(str(game.get("commence_time", "")).replace("Z", "+00:00"))
        if start.tzinfo is not None:
            when = start.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, OverflowError):
        pass
    sport = game.get("sport_title") or game.get("sport_key", "")
    title = "%s @ %s" % (game.get("away_team", "?"), game.get("home_team", "?"))
    if sport:
        title += "  [%s]" % sport
    savings = []
    body = []
    for mk, shop in markets.items():
        if body:
            body.append("")
        savings.append(render_market(mk, shop, decimal, use_color, body))
    if not body:
        return savings
    out.append("")
    out.append(paint("%s  (%s)" % (title, when), BOLD, use_color))
    out.extend(body)
    return savings


# ---------------------------------------------------------------- main

def example_games(sport_key):
    """One fictional full-game moneyline board with prices observed together."""
    if sport_key != "basketball_nba":
        return []
    books = []
    for key, sides in (
        ("north", [("Comets", -110), ("Owls", -110)]),
        ("south", [("Owls", -125), ("Comets", 105)]),
    ):
        outcomes = [{"name": team, "price": price} for team, price in sides]
        books.append({"key": key, "markets": [{"key": "h2h", "outcomes": outcomes}]})
    return [{"id": "rehearsal-1", "sport_key": sport_key,
             "commence_time": "2026-10-01T23:00:00Z", "home_team": "Comets",
             "away_team": "Owls", "bookmakers": books}]


def resolve_query(query):
    """Return (sport_keys, team_filter)."""
    q = query.strip()
    low = q.lower()
    if low in SPORT_ALIASES:
        return [SPORT_ALIASES[low]], None
    if "_" in low:
        return [low], None
    return None, low


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Compare matched prices and quoted overrounds by book. "
                    "Use --example offline. Sandbox by default; "
                    "set PARLAY_API_KEY for live odds from parlay-api.com.")
    ap.add_argument("query", nargs="?", help="a sport (nba, nfl, mlb, nhl, epl, tennis, "
                                  "or any sport_key like basketball_nba) or a "
                                  "team name to search for (e.g. 'Lakers')")
    ap.add_argument("--sport", help="restrict a team search to one sport_key")
    ap.add_argument("--markets", default="h2h",
                    help="comma list: h2h, spreads, totals (default: h2h)")
    ap.add_argument("--regions", default="us", help="regions param (default: us)")
    ap.add_argument("--books", help="comma list of bookmaker keys to include")
    ap.add_argument("--decimal", action="store_true", help="show decimal odds")
    ap.add_argument("--live", action="store_true",
                    help="force live mode (requires PARLAY_API_KEY)")
    ap.add_argument("--sandbox", action="store_true",
                    help="force sandbox mode even if a key is set")
    ap.add_argument("--example", action="store_true",
                    help="use the built-in fictional NBA moneyline board offline")
    ap.add_argument("--input", metavar="MATCH.json",
                    help="read one saved event with a sport_key and American prices offline")
    ap.add_argument("--no-color", action="store_true", help="disable ANSI colors")
    ap.add_argument("--list-aliases", action="store_true", help="list supported shortcuts without making a request")
    ap.add_argument("--json", action="store_true", help="write one JSON document")
    ap.add_argument("--sort", choices=["savings"], help="order games by average quoted hold difference")
    ap.add_argument("--top", type=int, metavar="N", help="display at most N games after sorting")
    args = ap.parse_args(argv)
    if args.list_aliases:
        for alias, key in sorted(SPORT_ALIASES.items()):
            print(alias, key)
        return 0
    if args.example:
        if args.live or args.sandbox or args.regions != "us":
            ap.error("--example uses a fixed local board; omit --live, --sandbox and region changes")
        if args.query is None:
            args.query = "nba"
    saved_event = None
    if args.input is not None:
        if (args.query is not None or args.sport or args.live or args.sandbox or args.example
                or args.regions != "us"):
            ap.error("--input reads one file locally. Omit sport queries and API mode options.")
        try:
            with open(args.input, encoding="utf-8") as stream:
                saved_event = json.load(stream)
            if not isinstance(saved_event, dict) or not isinstance(saved_event.get("sport_key"), str):
                raise ValueError("expected one event object with a sport_key")
            args.query = saved_event["sport_key"]
            if not args.query.strip():
                raise ValueError("expected a non-empty sport_key")
            validate_board([saved_event], args.query)
        except (OSError, ValueError, ApiError) as error:
            print("Could not read match file: %s" % error, file=sys.stderr)
            if args.json:
                print(json.dumps({"mode": "file", "games": [], "error": "invalid match file"}))
            return 3
    if not args.query or not args.query.strip():
        ap.error("a sport or team is required")
    if args.top is not None and args.top < 1:
        ap.error("--top must be a positive integer")

    api_key = "" if args.example or saved_event is not None else os.environ.get("PARLAY_API_KEY", "").strip()
    live = bool(api_key) and not args.sandbox
    if args.live and not api_key:
        print("error: --live needs PARLAY_API_KEY "
              "(free tier: https://parlay-api.com/signup)", file=sys.stderr)
        return 2
    use_color = sys.stdout.isatty() and not args.no_color

    sport_keys, team_filter = resolve_query(args.query)
    if saved_event is not None:
        sport_keys, team_filter = [args.query], None
    elif team_filter is not None:
        sport_keys = [SPORT_ALIASES.get(args.sport.lower(), args.sport)] if args.sport else list(TEAM_SEARCH_SPORTS)
    market_keys = [m.strip() for m in args.markets.split(",") if m.strip()]
    if not market_keys or any(market not in MARKET_LABELS for market in market_keys):
        ap.error("--markets accepts h2h, spreads and totals")
    books_filter = None
    if args.books:
        books_filter = {b.strip().lower() for b in args.books.split(",") if b.strip()}

    if saved_event is not None:
        mode = "offline saved event"
    elif args.example:
        mode = "offline example (fictional NBA moneyline)"
    elif live:
        mode = "live (key found in PARLAY_API_KEY)"
    else:
        mode = "sandbox: synthetic odds, no key needed. Set PARLAY_API_KEY for live odds."
    if not args.json:
        print("parlayapi line shopper | mode: %s" % mode)
        print("markers: * best price for that outcome, ! worst. "
              "hold = implied probabilities summed across outcomes, minus one.")

    ranked = []
    failed_sports = []
    empty_sports = []
    for position, sk in enumerate(sport_keys):
        try:
            if saved_event is not None:
                games = [saved_event]
            elif args.example:
                games = example_games(sk)
            else:
                games = fetch_odds(sk, args.markets, args.regions, live, api_key)
            validate_board(games, sk)
        except StopSearch as e:
            failed_sports.extend(sport_keys[position:])
            print("warning: %s: %s" % (sk, e), file=sys.stderr)
            break
        except ApiError as e:
            failed_sports.append(sk)
            print("warning: %s: %s" % (sk, e), file=sys.stderr)
            continue
        if not games and saved_event is None and not args.example:
            empty_sports.append(sk)
        for game in games:
            if game.get("sport_key") is None:
                game = dict(game, sport_key=sk)
            if team_filter is not None:
                haystack = ("%s %s" % (game.get("home_team", ""),
                                       game.get("away_team", ""))).lower()
                if team_filter not in haystack:
                    continue
            markets = {}
            for mk in market_keys:
                shop = shop_market(game, mk, books_filter)
                if shop is not None:
                    markets[mk] = shop
            if markets:
                average = sum(savings_cents(shop) for shop in markets.values()) / len(markets)
                ranked.append((average, sk, game, markets))

    if args.sort == "savings":
        ranked.sort(key=lambda item: item[0], reverse=True)
    selected = ranked[:args.top]
    if args.json:
        result = []
        for average, sk, game, markets in selected:
            result.append({
                "id": game.get("id"), "sport_key": game.get("sport_key") or sk,
                "home_team": game.get("home_team"), "away_team": game.get("away_team"),
                "commence_time": game.get("commence_time"), "average_savings_cents": average,
                "markets": {mk: market_json(shop, args.decimal) for mk, shop in markets.items()},
            })
        source = "example" if args.example else ("live" if live else "sandbox")
        if saved_event is not None:
            source = "file"
        report = {"mode": source, "query": args.query,
                  "odds_format": "decimal" if args.decimal else "american", "games": result}
        if failed_sports:
            report["failed_sports"] = failed_sports
        print(json.dumps(report, allow_nan=False))
        if failed_sports:
            return 3
        return 0 if result else 1

    out = []
    savings = []
    for _average, _sport, game, markets in selected:
        savings.extend(render_game(game, markets, args.decimal, use_color, out))

    if failed_sports:
        print("Incomplete search. Unavailable sports: %s." % ", ".join(failed_sports))
        if not out:
            return 3
    if not out:
        target = args.query if team_filter is None else "team '%s'" % args.query
        scope = "in the local example" if args.example else "in this search"
        print("\nNo comparable odds found for %s %s." % (target, scope))
        if empty_sports:
            print("The API returned no games for: %s (out of season, or nothing posted yet)."
                  % ", ".join(empty_sports))
        if len(sport_keys) == 1 and sport_keys[0].startswith("soccer_") and "h2h" in market_keys:
            print("Soccer h2h needs two distinct books each pricing home, draw and away.")
        if team_filter is not None and not args.sport and not args.example:
            print("Searched: %s. Narrow or widen with --sport <sport_key>."
                  % ", ".join(sport_keys))
        return 1

    print("\n".join(out))
    if savings:
        print()
        print("Across %d matched market(s) in %d game(s): mean overround gap %.1f percentage points." %
              (len(savings), len(selected), sum(savings) / len(savings)))
    if args.example:
        print("Fictional prices from the built-in example.")
    elif saved_event is None and not live:
        print("These are synthetic sandbox odds. Run with PARLAY_API_KEY set "
              "to check the books and markets returned to your account.")
    return 3 if failed_sports else 0


if __name__ == "__main__":
    sys.exit(main())
