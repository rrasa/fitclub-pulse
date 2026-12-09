"""Validate: pengecekan setelah load. Cetak PASS/FAIL untuk tiap check."""
import logging

from psycopg2 import sql

from etl.db import get_connection, setup_logging
from etl.extract import EXTRACT_CONFIG
from etl.load import LOAD_CONFIG

log = logging.getLogger("validate")


class ValidationError(Exception):
    """Dilempar jika ada pengecekan yang FAIL."""


def scalar(conn, query: str):
    with conn.cursor() as cur:
        cur.execute(query)
        return cur.fetchone()[0]


def table_count(conn, table: str, schema: str | None = None) -> int:
    ident = (sql.SQL("{}.{}").format(sql.Identifier(schema), sql.Identifier(table))
             if schema else sql.Identifier(table))
    with conn.cursor() as cur:
        cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(ident))
        return cur.fetchone()[0]


def run_validate() -> list[tuple[str, str]]:
    log.info("=== VALIDATE START ===")
    src = get_connection("OLTP_DB")
    stg = get_connection("STAGING_DB")
    dw = get_connection("DW_DB")
    results: list[tuple[str, str]] = []

    def check(name: str, actual, expected) -> None:
        ok = actual == expected
        status = "PASS" if ok else "FAIL"
        results.append((name, status))
        log.info("[%s] %s | actual=%s | expected=%s", status, name, actual, expected)

    try:
        # 1. Row count: staging oltp = sumber
        for table in EXTRACT_CONFIG:
            check(f"Row count staging.oltp.{table} = source",
                  table_count(stg, table, "oltp"), table_count(src, table))

        # 2. Row count: dw_db = staging dw
        for table in LOAD_CONFIG:
            check(f"Row count dw_db.{table} = staging.dw",
                  table_count(dw, table), table_count(stg, table, "dw"))

        # 3. Fact grain: jumlah baris fakta = jumlah baris transaksi sumber
        check("Grain fact_merchandise_sales = sold_via (OLTP)",
              table_count(dw, "fact_merchandise_sales"),
              table_count(src, "sold_via"))
        check("Grain fact_pass_sales = one_day_pass (OLTP)",
              table_count(dw, "fact_pass_sales"),
              table_count(src, "one_day_pass"))
        check("Grain fact_membership_payment = pays (OLTP)",
              table_count(dw, "fact_membership_payment"),
              table_count(src, "pays"))

        # 4. Totals: SUM fakta = hitungan langsung dari OLTP
        check("Total merchandise (fakta = OLTP)",
              scalar(dw, "SELECT COALESCE(SUM(sales_amount),0) FROM fact_merchandise_sales"),
              scalar(src, """SELECT COALESCE(SUM(sv.quantity * m.mrch_price),0)
                             FROM sold_via sv JOIN merchandise m ON m.mrch_id = sv.mrch_id"""))
        check("Total one day pass (fakta = OLTP)",
              scalar(dw, "SELECT COALESCE(SUM(pass_amount),0) FROM fact_pass_sales"),
              scalar(src, """SELECT COALESCE(SUM(pc.price),0)
                             FROM one_day_pass p
                             JOIN pass_category pc ON pc.pass_cat_id = p.pass_cat_id"""))
        check("Total membership (fakta = OLTP)",
              scalar(dw, "SELECT COALESCE(SUM(payment_amount),0) FROM fact_membership_payment"),
              scalar(src, """SELECT COALESCE(SUM(ms.mshp_price),0)
                             FROM pays p JOIN membership ms ON ms.mshp_id = p.mshp_id"""))

        # 5. Referential integrity
        fk_map = {
            "fact_merchandise_sales": [("date_key", "dim_date"),
                                       ("member_key", "dim_member"),
                                       ("merchandise_key", "dim_merchandise")],
            "fact_pass_sales": [("date_key", "dim_date"),
                                ("member_key", "dim_member"),
                                ("pass_cat_key", "dim_pass_category")],
            "fact_membership_payment": [("date_key", "dim_date"),
                                        ("member_key", "dim_member"),
                                        ("membership_key", "dim_membership")],
        }
        for fact, fks in fk_map.items():
            for col, dim in fks:
                orphan = scalar(dw, f"""SELECT COUNT(*) FROM {fact} f
                                        LEFT JOIN {dim} d ON d.{col} = f.{col}
                                        WHERE f.{col} IS NULL OR d.{col} IS NULL""")
                check(f"Integritas {fact}.{col} -> {dim}", orphan, 0)

        # 6. Duplikat business key di dimensi
        bk_map = {"dim_member": "memb_id", "dim_membership": "mshp_id",
                  "dim_pass_category": "pass_cat_id", "dim_merchandise": "mrch_id",
                  "dim_date": "date_key"}
        for dim, bk in bk_map.items():
            dup = scalar(dw, f"""SELECT COUNT(*) FROM (
                                    SELECT {bk} FROM {dim}
                                    GROUP BY {bk} HAVING COUNT(*) > 1) x""")
            check(f"Duplikat business key {dim}.{bk}", dup, 0)

        # 7. NULL di kolom wajib
        required = {
            "dim_member": ["member_key", "memb_id", "memb_name", "memb_zip"],
            "dim_membership": ["membership_key", "mshp_id", "mshp_name", "mshp_price"],
            "dim_pass_category": ["pass_cat_key", "pass_cat_id", "cat_name", "price"],
            "dim_merchandise": ["merchandise_key", "mrch_id", "mrch_name", "mrch_price"],
            "dim_date": ["date_key", "full_date", "year_num", "is_weekend"],
            "fact_merchandise_sales": ["date_key", "member_key", "merchandise_key",
                                       "st_id", "quantity", "sales_amount"],
            "fact_pass_sales": ["date_key", "member_key", "pass_cat_key",
                                "pass_id", "pass_amount"],
            "fact_membership_payment": ["date_key", "member_key", "membership_key",
                                        "payment_amount"],
        }
        for table, cols in required.items():
            cond = " OR ".join(f"{c} IS NULL" for c in cols)
            nulls = scalar(dw, f"SELECT COUNT(*) FROM {table} WHERE {cond}")
            check(f"NULL di kolom wajib {table}", nulls, 0)
    finally:
        src.close()
        stg.close()
        dw.close()

    failed = [name for name, status in results if status == "FAIL"]
    passed = len(results) - len(failed)
    log.info("=== VALIDATE: %d PASS, %d FAIL (total %d) ===",
             passed, len(failed), len(results))
    if failed:
        raise ValidationError(f"{len(failed)} check FAIL: " + "; ".join(failed))
    return results


if __name__ == "__main__":
    setup_logging()
    run_validate()