"""Orkestrasi pipeline: extract -> transform -> load -> validate."""
import logging
import sys
from datetime import datetime

from etl.db import setup_logging
from etl.extract import run_extract
from etl.transform import run_transform
from etl.load import run_load
from etl.validate import run_validate

log = logging.getLogger("main")


def log_rows(step: str, rows: dict) -> None:
    for table, n in rows.items():
        log.info("  [%s] %-26s %6d baris", step, table, n)


def run_pipeline() -> bool:
    start = datetime.now()
    log.info("=" * 60)
    log.info("PIPELINE START: %s", start.strftime("%Y-%m-%d %H:%M:%S"))
    log.info("=" * 60)

    results = {}      # step -> {tabel: jumlah baris}
    failed_step = None
    error = None

    steps = [
        ("EXTRACT", run_extract),
        ("TRANSFORM", run_transform),
        ("LOAD", run_load),
    ]

    try:
        for name, func in steps:
            failed_step = name
            results[name] = func()
        failed_step = "VALIDATE"
        checks = run_validate()
        failed_step = None
    except Exception as exc:  # berhenti langsung pada kegagalan pertama
        error = exc
        checks = []

    end = datetime.now()
    success = failed_step is None

    # ---------------- Ringkasan ----------------
    log.info("=" * 60)
    log.info("RINGKASAN PIPELINE")
    log.info("Mulai   : %s", start.strftime("%Y-%m-%d %H:%M:%S"))
    log.info("Selesai : %s", end.strftime("%Y-%m-%d %H:%M:%S"))
    log.info("Durasi  : %.2f detik", (end - start).total_seconds())
    for step, rows in results.items():
        log_rows(step, rows)
    if checks:
        passed = sum(1 for _, s in checks if s == "PASS")
        log.info("  [VALIDATE] %d dari %d check PASS", passed, len(checks))
    if success:
        log.info("STATUS  : SUKSES")
    else:
        log.error("STATUS  : GAGAL di langkah %s -> %s: %s",
                  failed_step, type(error).__name__, error)
        log.error("Langkah setelahnya tidak dijalankan.")
    log.info("=" * 60)
    return success


if __name__ == "__main__":
    setup_logging()
    sys.exit(0 if run_pipeline() else 1)