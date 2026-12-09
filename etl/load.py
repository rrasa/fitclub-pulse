"""Load: salin staging_db.dw -> dw_db dengan full reload dalam satu transaksi."""
import logging
import time

from psycopg2 import sql
from psycopg2.extras import execute_values

from etl.db import get_connection, setup_logging

log = logging.getLogger("load")

BATCH_SIZE = 5000

# Urutan load: dimensi dulu, fakta kemudian.
# Format: nama_tabel -> (daftar kolom, kolom identity untuk sinkron sequence)
LOAD_CONFIG = {
    "dim_date": (
        ["date_key", "full_date", "day_of_month", "month_num", "month_name",
         "quarter_num", "year_num", "day_of_week", "day_name", "is_weekend"],
        None,
    ),
    "dim_member": (["member_key", "memb_id", "memb_name", "memb_zip"], "member_key"),
    "dim_membership": (["membership_key", "mshp_id", "mshp_name", "mshp_price"], "membership_key"),
    "dim_pass_category": (["pass_cat_key", "pass_cat_id", "cat_name", "price"], "pass_cat_key"),
    "dim_merchandise": (["merchandise_key", "mrch_id", "mrch_name", "mrch_price"], "merchandise_key"),
    "fact_merchandise_sales": (
        ["sales_key", "date_key", "member_key", "merchandise_key", "st_id",
         "quantity", "unit_price", "sales_amount"],
        "sales_key",
    ),
    "fact_pass_sales": (
        ["pass_sales_key", "date_key", "member_key", "pass_cat_key", "pass_id", "pass_amount"],
        "pass_sales_key",
    ),
    "fact_membership_payment": (
        ["payment_key", "date_key", "member_key", "membership_key", "payment_amount"],
        "payment_key",
    ),
}


class LoadError(Exception):
    """Dilempar jika load gagal atau jumlah baris tidak cocok."""


def clear_warehouse(dw_cur) -> None:
    """Hapus fakta dulu, baru dimensi (kebalikan urutan load)."""
    for table in reversed(list(LOAD_CONFIG)):
        dw_cur.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(table)))
    log.info("dw_db dikosongkan (fakta dulu, lalu dimensi)")


def load_table(stg_conn, dw_cur, table: str, columns: list[str]) -> int:
    start = time.time()
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in columns)

    with stg_conn.cursor() as stg_cur:
        stg_cur.execute(
            sql.SQL("SELECT COUNT(*) FROM dw.{}").format(sql.Identifier(table)))
        staging_count = stg_cur.fetchone()[0]

    insert_sql = sql.SQL("INSERT INTO {} ({}) VALUES %s").format(
        sql.Identifier(table), cols)
    select_sql = sql.SQL("SELECT {} FROM dw.{} ORDER BY {}").format(
        cols, sql.Identifier(table), sql.Identifier(columns[0]))

    rows_loaded = 0
    src = stg_conn.cursor(name=f"load_{table}")
    src.itersize = BATCH_SIZE
    src.execute(select_sql)
    while True:
        batch = src.fetchmany(BATCH_SIZE)
        if not batch:
            break
        execute_values(dw_cur, insert_sql, batch, page_size=BATCH_SIZE)
        rows_loaded += len(batch)
    src.close()

    dw_cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
    dw_count = dw_cur.fetchone()[0]

    log.info("table=%s | staging=%d | loaded=%d | duration=%.2fs",
             table, staging_count, dw_count, time.time() - start)

    if not (staging_count == rows_loaded == dw_count):
        raise LoadError(
            f"Row count mismatch di '{table}': staging={staging_count}, "
            f"loaded={rows_loaded}, dw={dw_count}")
    return dw_count


def sync_sequence(dw_cur, table: str, id_col: str) -> None:
    """Samakan sequence identity dengan key terbesar, agar insert berikutnya aman."""
    dw_cur.execute(
        sql.SQL("SELECT COALESCE(MAX({}), 0) FROM {}").format(
            sql.Identifier(id_col), sql.Identifier(table)))
    max_key = dw_cur.fetchone()[0]
    dw_cur.execute("SELECT pg_get_serial_sequence(%s, %s)", (table, id_col))
    seq = dw_cur.fetchone()[0]
    if max_key >= 1:
        dw_cur.execute("SELECT setval(%s, %s, true)", (seq, max_key))
    else:
        dw_cur.execute("SELECT setval(%s, 1, false)", (seq,))
    log.info("sequence %s disinkronkan (max key = %d)", seq, max_key)


def run_load() -> dict:
    log.info("=== LOAD START (full reload) ===")
    stg_conn = get_connection("STAGING_DB")
    dw_conn = get_connection("DW_DB")
    stg_conn.set_session(readonly=True)

    summary = {}
    try:
        with dw_conn.cursor() as dw_cur:
            clear_warehouse(dw_cur)
            for table, (columns, id_col) in LOAD_CONFIG.items():
                summary[table] = load_table(stg_conn, dw_cur, table, columns)
                if id_col:
                    sync_sequence(dw_cur, table, id_col)
        dw_conn.commit()  # commit hanya jika semua tabel berhasil
        log.info("=== LOAD SUCCESS (%d tabel) ===", len(summary))
        return summary
    except Exception:
        dw_conn.rollback()
        log.exception("=== LOAD FAILED, dw_db di-rollback ===")
        raise
    finally:
        stg_conn.close()
        dw_conn.close()


if __name__ == "__main__":
    setup_logging()
    run_load()