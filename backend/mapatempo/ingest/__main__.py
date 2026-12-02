"""CLI de ingestão. Contrato: contracts/ingestion-cli.md."""

import argparse
import importlib
import json
import logging
import sys
from datetime import date

import psycopg
from psycopg.rows import dict_row

from mapatempo.config import settings
from mapatempo.ingest.common import Busy, Fetcher, Run

SOURCES = ("ibge", "sidra", "atlas", "open_meteo", "inmet")


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m mapatempo.ingest", description="Coleta dados de uma fonte.")
    parser.add_argument("source", choices=SOURCES)
    parser.add_argument("--from", dest="start", type=date.fromisoformat, metavar="AAAA-MM-DD")
    parser.add_argument("--to", dest="end", type=date.fromisoformat, metavar="AAAA-MM-DD")
    parser.add_argument("--municipality", metavar="CODIGO")
    args = parser.parse_args(argv)
    if args.source != "open_meteo" and (args.start or args.end or args.municipality):
        parser.error("--from, --to e --municipality só valem para open_meteo")
    if bool(args.start) != bool(args.end):
        parser.error("--from e --to devem ser usados juntos")
    if args.start and args.start > args.end:
        parser.error("--from deve ser anterior ou igual a --to")
    if args.municipality and not args.start:
        parser.error("--municipality exige --from e --to")
    return args


def main(argv: list[str] | None = None, http: Fetcher | None = None) -> int:
    args = parse(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config = settings()
    connector = importlib.import_module(f"mapatempo.ingest.{args.source}")
    with psycopg.connect(config.database_url, autocommit=True, row_factory=dict_row) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        try:
            run = Run.start(conn, args.source, config.raw_dir, args.start, args.end)
        except Busy:
            print(json.dumps({"run_id": None, "source": args.source, "status": "busy"}))
            return 3
        error = None
        try:
            connector.ingest(run, http or Fetcher(), start=args.start, end=args.end, municipality=args.municipality)
        except Exception as exception:
            logging.exception("a coleta de %s falhou", args.source)
            error = f"{type(exception).__name__}: {exception}"
        status = run.finish(error)
    print(json.dumps({"run_id": str(run.id), "source": run.source, "status": status, **run.counts}))
    return 1 if run.errors else 0


if __name__ == "__main__":
    sys.exit(main())
