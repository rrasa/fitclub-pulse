"""Extract: salin data dari oltp_db ke staging_db (schema oltp) apa adanya."""
import logging
import time

from psycopg2 import sql
from psycopg2.extras import execute_values

from etl.db import get_connection, setup_logging

log = logging.getLogger("extract")

BATCH_SIZE = 5000

# Daftar tabel dan kolom yang dibutuhkan (berasal dari mapping, Langkah 0).
# Tidak memakai SELECT *.
EXTRACT_CONFIG = {
    "member":        ["memb_id", "memb_name", "memb_zip"],
    "membership":    ["mshp_id", "mshp_name", "mshp_price"],
    "pays":          ["memb_id", "mshp_id", "pay_date"],
    "pass_category": ["pass_cat_id", "cat_name", "price"],
    "one_day_pass":  ["pass_id", "pass_date", "pass_cat_id", "memb_id"],
    "merchandise":   ["mrch_id", "mrch_name", "mrch_price"],
    "sale_transact": ["st_id", "st_date", "memb_id"],
    "sold_via":      ["st_id", "mrch_id", "quantity"],
}


class ExtractError(Exception):
    """Dilempar jika jumlah baris sumber dan staging berbeda."""


def extract_table(src_conn, stg_conn, table: str, columns: list[str]) -> dict:
    start = time.time()
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in columns)

    # 1. Hitung baris di sumber
    with src_conn.cursor() as cur:
        cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
        source_count = cur.fetchone()[0]

    # 2. Kosongkan tabel staging
    with stg_conn.cursor() as cur:
        cur.execute(sql.SQL("TRUNCATE TABLE oltp.{}").format(sql.Identifier(table)))

    # 3. Baca dari sumber per batch, masukkan ke staging per batch
    insert_sql = sql.SQL("INSERT INTO oltp.{} ({}) VALUES %s").format(
        sql.Identifier(table), cols
    )
    select_sql = sql.SQL("SELECT {} FROM {}").format(cols, sql.Identifier(table))

    rows_extracted = 0
    src_cur = src_conn.cursor(name=f"cur_{table}")  # server-side cursor
    src_cur.itersize = BATCH_SIZE
    src_cur.execute(select_sql)
    with stg_conn.cursor() as stg_cur:
        while True:
            batch = src_cur.fetchmany(BATCH_SIZE)
            if not batch:
                break
            execute_values(stg_cur, insert_sql, batch, page_size=BATCH_SIZE)
            rows_extracted += len(batch)
    src_cur.close()

    # 4. Hitung baris di staging
    with stg_conn.cursor() as cur:
        cur.execute(sql.SQL("SELECT COUNT(*) FROM oltp.{}").format(sql.Identifier(table)))
        rows_loaded = cur.fetchone()[0]

    duration = time.time() - start
    log.info(
        "table=%s | extracted=%d | loaded=%d | duration=%.2fs",
        table, rows_extracted, rows_loaded, duration,
    )

    # 5. Cocokkan jumlah baris
    if not (source_count == rows_extracted == rows_loaded):
        raise ExtractError(
            f"Row count mismatch di '{table}': source={source_count}, "
            f"extracted={rows_extracted}, staging={rows_loaded}"
        )

    return {"table": table, "extracted": rows_extracted, "loaded": rows_loaded}


def run_extract() -> dict:
    """Jalankan extract semua tabel. Return {tabel: jumlah_baris}."""
    log.info("=== EXTRACT START ===")
    src_conn = get_connection("OLTP_DB")
    stg_conn = get_connection("STAGING_DB")
    # Snapshot konsisten di sumber selama extract berjalan
    src_conn.set_session(isolation_level="REPEATABLE READ", readonly=True)

    summary = {}
    try:
        for table, columns in EXTRACT_CONFIG.items():
            result = extract_table(src_conn, stg_conn, table, columns)
            summary[table] = result["loaded"]
        stg_conn.commit()  # commit hanya jika semua tabel cocok
        log.info("=== EXTRACT SUCCESS (%d tabel) ===", len(summary))
        return summary
    except Exception:
        stg_conn.rollback()
        log.exception("=== EXTRACT FAILED, staging di-rollback ===")
        raise
    finally:
        src_conn.close()
        stg_conn.close()


if __name__ == "__main__":
    setup_logging()
    run_extract()