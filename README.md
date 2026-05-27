# LAX → NKG Flight Price Tracker

Tracks round-trip economy airfare from Los Angeles (LAX) to Nanjing (NKG) for late-June 2026 travel, building a price surface: **price = f(booking_day, departure_date)**.

---

## Constraints enforced

| Constraint | Value |
| --- | --- |
| Route | LAX → NKG, round trip |
| Departure window | 2026-06-24 to 2026-06-30 |
| Stay length | 28–32 days |
| Stops | Exactly 1 each way |
| Airline | Single marketing airline (same both legs) |
| Cabin | Economy |

---

## Quick start

```bash
# 1. Create virtualenv and install dependencies
make setup
source .venv/bin/activate

# 2. Run the full demo pipeline (generates 30 days of mock data)
make pipeline

# 3. Open outputs
open output/heatmap_booking_vs_departure.html
open output/report.md
```

---

## Project structure

```
flight-tracker/
├── config.yaml                  ← Route, date, and filter settings
├── requirements.txt
├── Makefile                     ← Convenience targets
├── src/
│   ├── main.py                  ← CLI entry point
│   ├── schema.py                ← FlightObservation dataclass
│   ├── filters.py               ← Strict itinerary filter
│   ├── database.py              ← SQLite + CSV persistence
│   ├── analyzer.py              ← Pandas analysis pipeline
│   ├── visualizer.py            ← Plotly charts
│   └── reporter.py              ← Markdown report
├── adapters/
│   ├── mock_source.py           ← Synthetic price generator
│   ├── trip_manual.py           ← Manual capture from Trip.com
│   ├── google_flights_manual.py ← Manual capture from Google Flights
│   └── skyscanner_manual.py     ← Manual capture from Skyscanner
├── data/
│   ├── raw/                     ← Input files (JSON templates)
│   │   └── template_manual.json ← Fill this in for each search session
│   └── processed/               ← Auto-generated CSVs + SQLite DB
└── output/                      ← Charts, summary CSVs, report.md
```

---

## Daily workflow (recommended)

### Option A — Mock data (development / demo)

```bash
python -m src.main ingest --source mock --days-back 0
python -m src.main analyze
python -m src.main report
```

Or in one step:

```bash
make pipeline
```

### Option B — Manual capture from a real website

1. **Search** on Trip.com, Google Flights, or Skyscanner for the dates you want.
2. **Copy** `data/raw/template_manual.json` to a new file named by today's date:
   ```bash
   cp data/raw/template_manual.json data/raw/trip_2026-05-26.json
   ```
3. **Fill in** the results you see on screen (see field guidance below).
4. **Ingest**:
   ```bash
   python -m src.main ingest --source trip_manual --input data/raw/trip_2026-05-26.json
   ```
5. **Analyze and report**:
   ```bash
   python -m src.main analyze
   python -m src.main report
   ```

Repeat step 1–4 daily for each search session. The database accumulates observations over time, building up the price surface.

---

## CLI reference

```
python -m src.main <command> [options]

Commands:
  ingest      Ingest raw data from a source adapter
  analyze     Run analysis pipeline (writes CSV + plots to output/)
  report      Generate markdown report (output/report.md)
  pipeline    Ingest mock + analyze + report in one step

ingest options:
  --source    mock | trip_manual | google_flights_manual | skyscanner_manual
  --input     Path to input JSON file (required for manual adapters)
  --days-back N   For mock: generate N days of historical data (default: 0)

analyze options:
  --include-unknown-airline   Relax single-airline filter to include
                              ambiguous itineraries

report options:
  --output-dir DIR   Output directory (default: output/)

pipeline options:
  --days-back N   Days of historical mock data (default: 30)
```

---

## Filling in the template JSON

| Field | How to find it |
| --- | --- |
| `price_total_usd` | The total round-trip price shown (convert from CNY if needed) |
| `airline_marketing` | The airline brand name shown on the card |
| `airline_operating` | The operating carrier — may differ per segment |
| `stops_outbound` | Count from the "1 stop" label on the outbound leg |
| `stop_airports_outbound` | The layover airport IATA code (e.g. PEK, PVG, CAN) |
| `duration_outbound_minutes` | "14h 30m" → 870 |
| `single_airline_flag` | `yes` if same airline on both legs, `no` if mixed, `unknown` if unclear |
| `same_ticket_flag` | `yes` = one ticket, `no` = separate tickets (watch for this warning on Google/Skyscanner) |
| `fare_class` | Letter code shown in fare details, if visible |
| `booking_url_or_reference` | Copy the URL from the "Book" button |

---

## Outputs

After running `analyze` and `report`, you'll find:

| File | Description |
| --- | --- |
| `data/processed/all_observations.csv` | Every raw record ingested |
| `data/processed/filtered_observations.csv` | Records passing all constraints |
| `output/lowest_price_by_departure_date.csv` | Best price per departure date |
| `output/lowest_price_by_booking_day.csv` | Best price per booking day |
| `output/lowest_price_by_days_before.csv` | Best price per days-before-departure bucket |
| `output/lowest_price_matrix.csv` | 2-D price matrix (departure × booking day) |
| `output/airline_summary.csv` | Stats per airline |
| `output/heatmap_booking_vs_departure.html` | **Main visualization** |
| `output/price_vs_departure_date.html` | Line chart vs departure date |
| `output/price_vs_booking_day.html` | Line chart vs booking day |
| `output/price_vs_days_before_departure.html` | Line chart vs days before departure |
| `output/airline_price_comparison.html` | Box plot by airline |
| `output/report.md` | Markdown summary report |

---

## Configuration

Edit `config.yaml` to adjust dates, stay lengths, or filter rules:

```yaml
search:
  departure_date_start: "2026-06-24"
  departure_date_end: "2026-06-30"
  stay_lengths: [28, 29, 30, 31, 32]

filters:
  stops_outbound: 1
  stops_inbound: 1
  stay_min: 28
  stay_max: 32
  require_single_airline: true
  include_unknown_airline: false  # set true to keep ambiguous records
```

---

## Running tests

```bash
make test
# or
python -m pytest tests/ -v
```

---

## Anomaly detection and ranking score

- **Anomaly flag**: each observation is compared to the mean price for the same
  `(departure_date, airline)` combination across all booking days.
  A `low` flag means price is >15% below average (possible deal).
  A `high` flag means price is >15% above average.

- **Ranking score**: combines price and total flight time.
  `score = price_usd + (total_hours × $5/hr_penalty)`
  Lower score = better trade-off between cost and travel time.

---

## Architecture notes

- **Single database**: SQLite at `data/processed/flights.db`, primary key `record_id`
  (SHA-256 hash of key fields) prevents duplicate ingestion.
- **Adapter pattern**: all sources implement `BaseAdapter.parse()`, returning
  `list[FlightObservation]`. Adding a new source = one new file in `adapters/`.
- **Filtering is late**: all records are stored raw; filters are applied at analysis time,
  so you can relax or change constraints without re-ingesting.
- **PNG export**: requires `kaleido`. If unavailable, HTML output still works.
  Install with `pip install kaleido`.
