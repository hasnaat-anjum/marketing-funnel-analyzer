# Marketing Funnel Analyzer

A free, local, open-source command-line tool that turns a real leads CSV into a full marketing funnel diagnosis — stage-by-stage conversion, drop-off and bottleneck detection, per-channel attribution and CAC, cohort conversion, time-in-stage and stalled-lead alerts, and revenue (won + pipeline) — with reports in terminal, Markdown, JSON, CSV and self-contained HTML.

## The problem it fills

Marketers who want to know *where* their funnel leaks usually have three bad options: paid SaaS like Funnelytics (~$99/month), heavy self-hosted stacks that need Docker and ClickHouse, or free browser calculators and single-script tools that only count rows — no lead-level data, no history, no channel attribution, no alerts. There is no free, local, open-source tool that takes a real leads CSV and gives a complete funnel diagnosis.

**Marketing Funnel Analyzer is that tool.** One CSV in, a full diagnosis out — on your own machine, with your data never leaving it.

## Who it helps

- **Freelancers and small agencies** — show a client exactly where their leads drop off, with numbers, not guesses.
- **Marketers and founders** — find the bottleneck stage, the weakest channel and the stalled leads worth chasing today.
- **Sellers and small businesses** — see which channel actually brings buyers, what each customer costs (CAC), and what the open pipeline is worth.

## Features

- **Lead store** — atomic JSON store with a `.bak` backup of the last good copy and automatic recovery if the file is ever corrupted; import history kept in the store.
- **CSV import with header aliases** — `lead_id`/`id`, `channel`/`source`, `stage`/`status`, `entered_date`/`date`, `value`/`revenue`, `cost`/`spend` and more, matched case-insensitively. Bad rows are reported and skipped; good rows still import. Duplicate `lead_id`s are skipped.
- **Full funnel analysis** — stage counts, stage-to-stage conversion %, drop-off counts and %, overall conversion (first stage → Purchase), and named bottleneck detection (largest relative drop).
- **Channel attribution** — conversion, won value and pipeline value per channel, best/worst channel, and CAC per channel when spend is supplied (spend CSV or `config set spend`).
- **Cohorts** — conversion by entry month (the month of each lead's recorded entry date), so you can see whether the funnel is improving or slipping.
- **Time in stage + stalled-lead alerts** — average days per stage and a ranked list of leads stuck in one stage longer than a configurable threshold (default 14 days).
- **Ranked alerts** — biggest drop-off, stalled leads, a channel converting far below average, and a cohort with falling conversion, sorted by severity.
- **Money in integer cents** — no float drift, ever. Values display as `$X,XXX.XX`.
- **Five report formats** — terminal dashboard, Markdown, JSON, CSV, and a self-contained HTML report with an inline SVG funnel chart (no JavaScript, no external files).
- **Configurable funnel** — change the stage list or the stalled threshold with the `config` command; custom stage lists work end to end.
- **Standard library only** — Python 3.10+, zero third-party dependencies.

## How to use

```bash
# 1. Create a store (a funnel-data.json file in the current folder)
python -m funnel_analyzer init

# 2. Import your leads (see examples/demo-leads.csv for the format)
python -m funnel_analyzer import leads.csv

# 3. Optionally import what you spent per channel (for CAC)
python -m funnel_analyzer import-spend spend.csv
# ...or set it directly:
python -m funnel_analyzer config set spend "Google Search" 1200

# 4. See the dashboard
python -m funnel_analyzer dashboard
```

Example dashboard (from the included demo data, as of 2026-11-30):

```
==============================================================
MARKETING FUNNEL DASHBOARD
As of 2026-11-30  |  Total leads: 120
==============================================================

FUNNEL
  Awareness       reached  120  current   19  conv      —  lost    0 (—)
  Interest        reached  101  current   26  conv  84.2%  lost   19 (15.8%)
  Consideration   reached   75  current   32  conv  74.3%  lost   26 (25.7%)
  Intent          reached   43  current   15  conv  57.3%  lost   32 (42.7%)
  Purchase        reached   28  current   18  conv  65.1%  lost   15 (34.9%)
  Retention       reached   10  current   10  conv  35.7%  lost   18 (64.3%)

Overall conversion (first stage -> Purchase): 23.3% (28 purchases)
Bottleneck: Purchase -> Retention lost 18 leads (64.3%)

MONEY
  Won value:      $30,274.00
  Pipeline value: $12,571.75

CHANNELS
  Google Search    leads   44  purchases  10  conv  22.7%  won $13,099.00  CAC    $185.00
  Facebook Ads     leads   28  purchases   7  conv  25.0%  won  $5,008.00  CAC    $200.00
  Instagram        leads   22  purchases   7  conv  31.8%  won  $8,097.00  CAC    $135.71
  LinkedIn         leads   17  purchases   3  conv  17.6%  won  $3,305.00  CAC    $240.00
  Referral         leads    9  purchases   1  conv  11.1%  won    $765.00  CAC          —
  Best channel: Instagram (31.8%)  |  Worst: Referral (11.1%)
```

### All commands

| Command | What it does |
|---|---|
| `init` | Create a new empty funnel store |
| `import <csv>` | Import leads from a CSV file |
| `import-spend <csv>` | Import per-channel spend (for CAC) |
| `add --id L-101 --name "Ayesha" --channel "Google Search" --stage Awareness --date 2026-11-20 --value 250` | Add one lead |
| `move <lead-id> <stage> [--date]` | Move a lead to another stage (recorded in its history) |
| `list [--stage] [--channel] [--limit]` | List leads, optionally filtered |
| `dashboard [--as-of YYYY-MM-DD]` | Terminal funnel dashboard |
| `report [--format md\|json\|csv\|html] [--output FILE] [--as-of DATE]` | Generate a report |
| `alerts [--as-of DATE]` | Ranked funnel alerts |
| `channels` | Per-channel funnel stats |
| `cohorts` | Conversion by entry month |
| `config show` | Show stages, threshold and spend |
| `config set threshold 21` | Change the stalled-lead threshold (days) |
| `config set spend "Google Search" 1200` | Set spend for a channel |
| `config set stages "Seen,Clicked,Bought"` | Replace the funnel stages |
| `export [--format csv\|json] [--output FILE]` | Export all leads |

Use `--store <path>` before any command to keep the store somewhere else, e.g. `python -m funnel_analyzer --store ~/leads.json dashboard`.

### Leads CSV format

```csv
lead_id,name,email,channel,stage,entered_date,value,cost
L-001,Emma Larsen,emma@example.com,Google Search,Interest,2026-11-10,250,12.50
```

- `lead_id` is required and must be unique. `stage` is matched case-insensitively against your configured stages (default: Awareness → Interest → Consideration → Intent → Purchase → Retention).
- `entered_date` is the date the lead entered its current stage (YYYY-MM-DD). It drives time-in-stage, stalled alerts and cohorts.
- `value` is the deal value and `cost` the acquisition cost — plain numbers, `$1,250.50` and `1,250.50` all work. Both are stored as integer cents.

### How the numbers are defined

- **Reached a stage** — a lead's furthest stage (current stage or any stage in its history) is at or beyond that stage. A lead sitting in Intent has necessarily passed Awareness, Interest and Consideration.
- **Conversion** — reached[next] / reached[prev]. **Overall conversion** — reached[Purchase] / reached[first stage].
- **Won value** — sum of the value of every lead that reached Purchase.
- **Pipeline value** — open leads weighted by how far they travelled: value × furthest-stage-index / purchase-stage-index, in integer cents.
- **CAC** — channel spend / customers (leads that reached Purchase) for that channel.
- **Stalled lead** — in one stage longer than the threshold (default 14 days) as of the reference date (`--as-of`, default today).

## Demo

The `examples/` folder has a realistic demo set — 120 leads across 5 channels (Google Search, Facebook Ads, Instagram, LinkedIn, Referral) over Sep–Nov 2026, plus per-channel spend:

```bash
python -m funnel_analyzer init
python -m funnel_analyzer import examples/demo-leads.csv
python -m funnel_analyzer import-spend examples/demo-spend.csv
python -m funnel_analyzer dashboard --as-of 2026-11-30
python -m funnel_analyzer report --format html --as-of 2026-11-30 --output demo-report.html
```

`examples/demo-report.md` is the Markdown report generated from this exact demo data (as of 2026-11-30). Its headline numbers, verified by hand against the CSV:

- **Total leads:** 120 — **Overall conversion:** 23.3% (28 purchases)
- **Bottleneck:** Purchase → Retention, 18 leads lost (64.3%)
- **Best channel:** Instagram, 31.8% conversion — **Worst:** Referral, 11.1%
- **Won value:** $30,274.00 — **Pipeline value:** $12,571.75
- **Cohorts improving:** Sep 14.3% → Oct 22.5% → Nov 28.8% conversion
- **Alerts:** 86 leads stalled over 14 days (the demo data is a neglected funnel — exactly what the alerts are for)

## Tests

```bash
python -m unittest discover -s tests
```

160 tests covering CSV import aliases, bad-row tolerance and dedup, stage validation and rejected moves, conversion/drop-off math on a hand-computed fixture, bottleneck detection, channel attribution and CAC, cohort math, time-in-stage/stalled logic, integer-cents money handling, store round-trip and `.bak` recovery, all five report formats, and end-to-end CLI flows.

## Technologies

- Python 3.10+ standard library only — no third-party dependencies (`argparse`, `csv`, `json`, `unittest`, `datetime`)
- Atomic JSON store (`os.replace` + `.bak` backup) so a crash can never corrupt your leads

## Project structure

```
marketing-funnel-analyzer/
├── funnel_analyzer/
│   ├── __init__.py      # package version
│   ├── __main__.py      # `python -m funnel_analyzer`
│   ├── cli.py           # argparse commands (init, import, add, move, ...)
│   ├── model.py         # stages, dates, lead records
│   ├── store.py         # atomic JSON store + .bak backup/recovery
│   ├── importers.py     # leads + spend CSV import (aliases, bad-row tolerance)
│   ├── analysis.py      # funnel math, channels, cohorts, alerts
│   ├── reports.py       # terminal / Markdown / JSON / CSV / HTML renderers
│   └── money.py         # integer-cents parsing and formatting
├── tests/               # 160 unittest tests
├── examples/
│   ├── demo-leads.csv   # 120 demo leads, 5 channels, Sep–Nov 2026
│   ├── demo-spend.csv   # per-channel spend for CAC
│   └── demo-report.md   # Markdown report generated from the demo data
├── README.md
├── LICENSE
├── requirements.txt     # stdlib only — no dependencies
└── .gitignore
```

## License

MIT — see [LICENSE](LICENSE).
