"""Fungsi bantu koneksi dan logging."""
import logging
import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / "config" / ".env")


def get_connection(db_env_name: str):
    """Buka koneksi. db_env_name: 'OLTP_DB', 'STAGING_DB', atau 'DW_DB'."""
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        dbname=os.getenv(db_env_name),
    )


def setup_logging():
    """Log ke layar dan ke logs/etl.log."""
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "etl.log", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
