"""Flight tracker CLI.

Usage examples
--------------
  python -m src.main ingest --source mock --days-back 30
  python -m src.main ingest --source trip_manual --input data/raw/trip_2026-05-21.json
  python -m src.main analyze
  python -m src.main report
  python -m src.main pipeline --days-back 30
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.utils import load_config, setup_logging, ensure_dirs

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Sub-commands
# ---------------------------------------------------------------------------

def cmd_ingest(args: argparse.Namespace, config: dict) -> None:
    from adapters.base import get_adapter
    from src.database import get_connection, init_db, insert_observations

    adapter = get_adapter(args.source)

    kwargs: dict = {}
    if args.source == "mock":
        kwargs["days_back"] = args.days_back

    observations = adapter.ingest(
        raw_input=args.input,
        **kwargs,
    )

    db_path = Path(config["database"]["path"])
    with get_connection(db_path) as conn:
        init_db(conn)
        inserted, skipped = insert_observations(conn, observations)

    print(
        f"[ingest] source={args.source}  "
        f"parsed={len(observations)}  "
        f"inserted={inserted}  "
        f"skipped(dup)={skipped}"
    )


def cmd_analyze(args: argparse.Namespace, config: dict) -> None:
    import pandas as pd
    from src.database import get_connection, init_db, load_all_df, export_csv
    from src.analyzer import run_analysis
    from src.visualizer import generate_all_plots

    db_path = Path(config["database"]["path"])
    processed_dir = Path("data/processed")
    output_dir = Path(config["output"]["dir"])

    ensure_dirs(processed_dir, output_dir)

    with get_connection(db_path) as conn:
        init_db(conn)
        df_all = load_all_df(conn)

    if df_all.empty:
        print("[analyze] No data in database. Run 'ingest' first.")
        sys.exit(0)

    export_csv(df_all, processed_dir / "all_observations.csv")

    results = run_analysis(
        df_all,
        config,
        output_dir,
        include_unknown_airline=args.include_unknown_airline,
    )

    export_csv(
        results["filtered"],
        processed_dir / "filtered_observations.csv",
    )

    formats = config.get("output", {}).get("formats", ["html"])
    generate_all_plots(results, output_dir, formats)

    print(
        f"[analyze] all={len(df_all)}  "
        f"filtered={len(results['filtered'])}  "
        f"output={output_dir}"
    )


def cmd_report(args: argparse.Namespace, config: dict) -> None:
    import pandas as pd
    from src.database import get_connection, init_db, load_all_df
    from src.analyzer import run_analysis
    from src.reporter import generate_report

    db_path = Path(config["database"]["path"])
    output_dir = args.output_dir

    with get_connection(db_path) as conn:
        init_db(conn)
        df_all = load_all_df(conn)

    if df_all.empty:
        print("[report] No data. Run 'ingest' first.")
        sys.exit(0)

    results = run_analysis(df_all, config, output_dir)
    report_path = generate_report(df_all, results, config, output_dir)
    print(f"[report] Written → {report_path}")


def cmd_pipeline(args: argparse.Namespace, config: dict) -> None:
    """Ingest mock data, analyze, generate report."""
    args_ingest = argparse.Namespace(
        source="mock",
        input=None,
        days_back=args.days_back,
    )
    args_analyze = argparse.Namespace(include_unknown_airline=False)
    args_report = argparse.Namespace(
        output_dir=Path(config["output"]["dir"])
    )

    cmd_ingest(args_ingest, config)
    cmd_analyze(args_analyze, config)
    cmd_report(args_report, config)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description="LAX→NKG flight price tracker",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.yaml"),
        help="Path to config YAML (default: config.yaml)",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Debug logging"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # -- ingest --
    p_ingest = sub.add_parser("ingest", help="Ingest raw data from a source adapter")
    p_ingest.add_argument(
        "--source",
        required=True,
        choices=["mock", "trip_manual", "google_flights_manual", "skyscanner_manual"],
        help="Adapter to use",
    )
    p_ingest.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Input file path (required for manual adapters)",
    )
    p_ingest.add_argument(
        "--days-back",
        type=int,
        default=0,
        dest="days_back",
        help="For mock: also generate historical data N days back (default: 0 = today only)",
    )

    # -- analyze --
    p_analyze = sub.add_parser("analyze", help="Run analysis pipeline")
    p_analyze.add_argument(
        "--include-unknown-airline",
        action="store_true",
        dest="include_unknown_airline",
        help="Include records with ambiguous airline when filtering",
    )

    # -- report --
    p_report = sub.add_parser("report", help="Generate markdown report")
    p_report.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        dest="output_dir",
        help="Directory for report output (default: output/)",
    )

    # -- pipeline --
    p_pipeline = sub.add_parser(
        "pipeline", help="Run ingest(mock) + analyze + report in one step"
    )
    p_pipeline.add_argument(
        "--days-back",
        type=int,
        default=30,
        dest="days_back",
        help="Days of historical mock data to generate (default: 30)",
    )

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    setup_logging(logging.DEBUG if args.verbose else logging.INFO)

    from src.utils import reset_config_cache
    reset_config_cache()
    config = load_config(args.config)

    dispatch = {
        "ingest": cmd_ingest,
        "analyze": cmd_analyze,
        "report": cmd_report,
        "pipeline": cmd_pipeline,
    }
    dispatch[args.command](args, config)


if __name__ == "__main__":
    main()
