# parlayapi-line-shopper

**ParlayAPI account:** Free 1,000 credits a month, no card. Starter is $5 a month for 20,000 credits ([all plans](https://parlay-api.com/pricing)).

**First command**, no key needed (fictional prices, no API request):

```sh
git clone https://github.com/JacobiusMakes/parlayapi-line-shopper.git
cd parlayapi-line-shopper
python3 line_shopper.py --example
```

A Python command-line example for comparing prices in the sportsbook records
returned to your request. It marks relative best and worst prices and displays
hold arithmetic for those inputs. It does not establish that every book or
required selection is present.

The script uses Python 3.9+ and the standard library. With no configured key it
selects the sandbox request path; with your own key it can select account
requests. Verify current endpoint access and scope in the documentation before
a private evaluation.

## Run from your terminal

### Install with Homebrew on macOS

Add this project's formula source, install the released command, then run the built-in basketball example offline. The example works even if an API key is already configured.

```sh
brew tap jacobiusmakes/line-shopper https://github.com/JacobiusMakes/parlayapi-line-shopper.git
brew install jacobiusmakes/line-shopper/parlay-line-shopper
parlay-line-shopper --example
```

If you installed the command earlier, run `brew update` and then `brew upgrade jacobiusmakes/line-shopper/parlay-line-shopper` to pick up the latest release.

Look for the Comets at +105 in South's row. The package also includes a fictional soccer match. Run the following command to see what happens when only one bookmaker quotes all three sides.

```sh
parlay-line-shopper --input "$(brew --prefix parlay-line-shopper)/share/parlay-line-shopper/harbour-athletic.json"
```

The soccer example reports that two complete books are needed and exits with status 1. [Change the draw and rerun the comparison](https://jacobiusmakes.github.io/parlayapi-collections/soccer-draw/#compare-in-python).

### Run with pipx or uv

With [pipx](https://pipx.pypa.io/) installed, run the released Python package in an isolated environment. The first run downloads the wheel. The basketball example then works offline.

```sh
pipx run --spec https://github.com/JacobiusMakes/parlayapi-line-shopper/releases/download/v1.1.1/parlayapi_line_shopper-1.1.1-py3-none-any.whl parlay-line-shopper --example
```

With [uv](https://docs.astral.sh/uv/), run the same example and print decimal prices as JSON.

```sh
uvx --from https://github.com/JacobiusMakes/parlayapi-line-shopper/releases/download/v1.1.1/parlayapi_line_shopper-1.1.1-py3-none-any.whl parlay-line-shopper --example --json --decimal
```

Both commands use four fictional quotes. In the JSON output, find the Comets and Owls under `games[0].markets.h2h.outcomes`. Each team's `best` field names its bookmaker and decimal price when you select `--decimal`. South offers 2.05 on the Comets. North offers about 1.91 on the Owls.

## Check a saved soccer match

[Download the fictional match JSON](https://raw.githubusercontent.com/JacobiusMakes/parlayapi-line-shopper/v1.1.1/examples/harbour-athletic.json). Harbour FC and Athletic Vale each have a price at both books. North quotes the draw at +240. South leaves it out. To read the file with Python 3.9 or later, save the [released script](https://github.com/JacobiusMakes/parlayapi-line-shopper/releases/download/v1.1.1/line_shopper.py) alongside it and run the first command.

```sh
python3 line_shopper.py --input harbour-athletic.json
```

The command explains that two books must each price home, draw and away before it can compare this soccer moneyline. It exits with status 1. To see a complete comparison, open the JSON in a text editor. Add `{"name": "Draw", "price": 250}` as a third outcome in South’s market, keeping the comma between outcomes. Save the file and run the command again. The table now shows both draw prices. The implied totals for North and South are 105.15% and 104.76%, respectively.

Use `--json` for the machine-readable result and `--decimal` for decimal display. Each saved file holds one event with its sport key, two team names, bookmaker keys and markets in American odds. The command reads the file locally even if an account key is configured. The soccer check covers a three-way `h2h` market, including feeds that label the draw `Tie`. Check the settlement terms before comparing quotes. You can also [change the draw quote in your browser](https://jacobiusmakes.github.io/parlayapi-collections/soccer-draw/).

## Read a comparison against its scope

Check event identity, period, outcome and signed line before comparing prices.
Missing selections, different settlement rules and unknown observation times
remain separate problems. A numerical price difference does not establish an
executable trade, realized savings or profit.

## Run a basketball comparison offline

Download [line_shopper.py](https://github.com/JacobiusMakes/parlayapi-line-shopper/releases/download/v1.1.1/line_shopper.py) into an empty folder and run it with Python 3.9 or later. The example uses four fictional quotes stored in the script.

```sh
python3 line_shopper.py --example
```

The Comets play the Owls. North lists both at −110. South lists the Owls at −125 and the Comets at +105. Match the outcome by team before comparing the books. The result is the following table.

```text
Owls @ Comets  [basketball_nba]  (2026-10-01 23:00 UTC)
  h2h (moneyline)
  book              Comets         Owls     hold
  north             -110 !       -110 *     4.8%
  south             +105 *       -125 !     4.3%
  best line         +105         -110       1.2%
```

South has the higher price for the Comets. North has the higher price for the Owls. Taking the best displayed price for each side produces an overround of about 1.2%. The gap from the two books’ mean overround is 3.4 percentage points. Overround measures the prices in the table. Actual returns also depend on which bets were accepted and how the game ended.

For a machine-readable report, run `python3 line_shopper.py --example --json --decimal`. To see how a change in a win-probability assumption affects the same Comets quote, [run the comparison in R](https://jacobiusmakes.github.io/parlayapiR/articles/line-shopping-and-devigging.html).

## Request a sandbox board

From the clone above:

```bash
python3 line_shopper.py nba --sandbox
```

With [uv](https://docs.astral.sh/uv/) installed, use `uv run line_shopper.py nba --sandbox`. The sandbox returns generated examples. For a current check before signup, [open the public NBA preview](https://parlay-api.com/try).

## Plan a private evaluation

Record your polling window, interval, endpoints, pages and active days in the
free [workload planner](https://parlay-api.com/tools/api-workload?utm_source=github&utm_medium=tool_readme&utm_campaign=line-shopper).
It needs no account or key and makes no API requests. Leave credit cost unknown
until you verify the cost of your exact request shape.

For several request shapes with different or unknown unit costs, use the
[offline request-budget kit](https://github.com/JacobiusMakes/parlayapi-notebooks/tree/main/labs/request-budget).
It includes a CSV template, exact JSON export and a self-contained notebook
for Python 3.9 or later. Unpriced work keeps the total credit estimate unknown.

## Account requests

Create your own [account](https://parlay-api.com/signup?utm_source=github&utm_medium=tool_readme&utm_campaign=line-shopper), set `PARLAY_API_KEY` through your private environment, then select a request. With `--live`, a missing key stops the command instead of showing fictional prices.

```bash
python3 line_shopper.py nfl --markets h2h,spreads,totals --live
python3 line_shopper.py "Lakers" --sport nba --live
```

For standard game odds in one region, those examples use 3 credits for NFL and 1 for NBA. The same Lakers search without `--sport nba` can query six sports. At one market and one region, 30 unrestricted searches a day for 30 days can use 5,400 credits. Restricting them to NBA uses 900. That fits the Free plan with 100 credits left for other requests. These estimates assume successful billable requests and no retries.

For the one-sport schedule, [start on Free](https://parlay-api.com/signup?utm_source=line_shopper&utm_medium=readme&utm_campaign=cli_search_scope&utm_content=nba). If you need the full six-sport schedule, [review Starter at $5 a month for 20,000 credits](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=line_shopper&utm_medium=readme&utm_campaign=cli_search_scope&utm_content=all_sports). Already have an account? [Check your usage](https://parlay-api.com/dashboard) first.

A completed search with no comparable game exits with status 1. An incomplete search exits with status 3. The command stops on HTTP 401, 402, 403 or 429. It never retries automatically.

* For 401, check the key privately. For a billing refusal, review your existing account before considering another plan.
* For insufficient credits, check usage and the reset time when supplied. An unrecognized 403 can have other causes.
* For 429, pause requests. The warning includes the wait when the server gives it in seconds.

Account requests use your own entitlement and allowance. Verify exact returned sport, bookmaker, market and timestamp fields. Current terms, allowances and request-cost rules are in the [documentation](https://parlay-api.com/docs) and [pricing](https://parlay-api.com/pricing).

## Usage

```text
line_shopper.py QUERY [options]

QUERY                a sport (nba, nfl, mlb, nhl, epl, tennis, ncaaf, mma, wnba,
                     or any raw sport_key like basketball_nba), or a team name
                     to search for (e.g. "Lakers", "Chiefs")

--sport SPORT_KEY    restrict a team-name search to one sport
--markets LIST       comma list: h2h, spreads, totals (default: h2h)
--regions LIST       regions parameter (default: us)
--books LIST         only compare these bookmaker keys (e.g. draftkings,fanduel)
--decimal            show decimal odds instead of American
--live               force live mode (requires PARLAY_API_KEY)
--sandbox            force sandbox mode even if a key is set
--no-color           disable ANSI colors
--json               emit one machine-readable document
--sort savings       sort by decreasing average quoted hold difference
--top N              show at most N comparable games (positive integer)
--example            compare two fictional NBA moneylines locally
--input MATCH.json   compare one saved event locally
--list-aliases       print the shortcut table offline and exit
```

A team-name query without --sport searches NBA, NFL, MLB, NHL, EPL, and tennis (one API request per sport in live mode).

## Compare a slate or one team

```sh
python3 line_shopper.py --list-aliases
python3 line_shopper.py nba --sandbox --sort savings --top 2
python3 line_shopper.py "Lakers" --sport nba --sandbox --books draftkings,fanduel --json
```

The default order follows the API. Sorting uses the mean difference across the comparable markets in each game. Ties preserve input order. The summary covers only displayed games. Both sorting and limiting happen locally after the response arrives. A smaller display limit makes the same API requests.

## JSON output

Pipe a fictional slate into a script with no account setup.

```sh
python3 line_shopper.py nba --sandbox --json --top 1 | python3 -m json.tool
```

The top-level fields describe the mode, query, price format and list of games. The local fixture returns `mode: "example"`. The existing JSON field `average_savings_cents` and the sort option `--sort savings` express a quoted overround gap in percentage points. Each market carries its matched outcomes, prices by book, best and worst quotes, cents gaps, per-book holds and shopped hold. Hold values are fractions. A gap uses the American-price cents scale even when `--decimal` changes the displayed price format. The quoted hold difference measures the supplied prices. It does not measure profit or money actually saved.

A completed team search with no comparable games produces this entire document and exits with status 1.

```json
{"mode":"sandbox","query":"Example Missing Team","odds_format":"american","games":[]}
```

A completed search with a result exits with 0. Invalid arguments exit with 2. If a request fails or its board is malformed, the command exits with 3 and the JSON includes a `failed_sports` array covering failed requests and any sports skipped after a refusal. A multi-sport search retains usable games from successful requests. Treat its results as partial whenever `failed_sports` is present. Diagnostics go to stderr. Use `--sport` to limit a team search to one request. The sandbox contains fictional fixtures and may have no examples for a supported catalogue key.

## How the math works

- Implied probability of an American price: 100 / (p + 100) for positive p, -p / (-p + 100) for negative p.
- A book's hold on a market = sum of the implied probabilities of its outcomes, minus 1.
- The best-line overround uses the highest observed price for each matched outcome across the compared books. Subtract it from the arithmetic mean of those books’ overrounds, then multiply by 100 to express the gap in percentage points.
- Cents between two prices use the standard line-shopping scale where +100 and -100 are both zero: -105 vs -110 is 5 cents, +145 vs +100 is 45 cents.
- Books sometimes hang different lines (a -3 spread vs -3.5). The tool only compares books quoting the most common line for that market and lists the others as not compared, so you never see apples-to-oranges prices flagged as best.

## What it is not

This is a one-command line shopper, not a betting framework. No polling loops, no bet placement, no bankroll logic. For pre-computed cross-book arbitrage, positive EV screens, consensus lines, player props, and streaming, see the full [ParlayAPI docs](https://parlay-api.com/docs).

## License and affiliation

MIT-licensed code, built by the [ParlayAPI](https://parlay-api.com) team. Sharing this code does not grant permission to redistribute API data. Verify the applicable data-use terms for your private project.

---

Explore the related source projects at [github.com/JacobiusMakes](https://github.com/JacobiusMakes).
