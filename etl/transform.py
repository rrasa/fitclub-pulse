"""Transform: baca staging.oltp, isi staging.dw. Semua di staging_db."""
import logging
import time

from etl.db import get_connection, setup_logging

log = logging.getLogger("transform")

UNKNOWN_KEY = -1


class TransformError(Exception):
    """Dilempar jika hasil transformasi tidak lolos pengecekan."""


# ---------------------------------------------------------------- 6a
def prepare(cur) -> None:
    """Kosongkan semua tabel dw. RESTART IDENTITY membuat surrogate key
    selalu mulai dari 1, sehingga hasil run kedua identik dengan run pertama."""
    cur.execute("""
        TRUNCATE TABLE
            dw.fact_merchandise_sales, dw.fact_pass_sales,
            dw.fact_membership_payment,
            dw.dim_member, dw.dim_membership, dw.dim_pass_category,
            dw.dim_merchandise, dw.dim_date
        RESTART IDENTITY CASCADE
    """)
    log.info("dw schema dikosongkan")


# ---------------------------------------------------------------- 6b
def transform_dim_date(cur) -> int:
    cur.execute("""
        SELECT date_trunc('year', MIN(dt))::date,
               (date_trunc('year', MAX(dt)) + interval '1 year - 1 day')::date
        FROM (SELECT pay_date  AS dt FROM oltp.pays
              UNION ALL SELECT pass_date FROM oltp.one_day_pass
              UNION ALL SELECT st_date   FROM oltp.sale_transact) x
    """)
    start, end = cur.fetchone()
    if start is None:
        raise TransformError("Tidak ada tanggal di staging, jalankan extract dulu")

    cur.execute("""
        INSERT INTO dw.dim_date
            (date_key, full_date, day_of_month, month_num, month_name,
             quarter_num, year_num, day_of_week, day_name, is_weekend)
        SELECT
            to_char(d, 'YYYYMMDD')::int,
            d::date,
            EXTRACT(DAY     FROM d)::smallint,
            EXTRACT(MONTH   FROM d)::smallint,
            (ARRAY['January','February','March','April','May','June','July',
                   'August','September','October','November','December'])
                [EXTRACT(MONTH FROM d)::int],
            EXTRACT(QUARTER FROM d)::smallint,
            EXTRACT(YEAR    FROM d)::smallint,
            EXTRACT(ISODOW  FROM d)::smallint,
            (ARRAY['Monday','Tuesday','Wednesday','Thursday','Friday',
                   'Saturday','Sunday'])[EXTRACT(ISODOW FROM d)::int],
            EXTRACT(ISODOW FROM d) IN (6, 7)
        FROM generate_series(%s::date, %s::date, interval '1 day') AS g(d)
    """, (start, end))
    log.info("dim_date: rentang %s s/d %s", start, end)
    return cur.rowcount


# ---------------------------------------------------------------- 6c
def transform_dim_member(cur) -> int:
    # Member Unknown (key -1) untuk transaksi tanpa member
    cur.execute("""
        INSERT INTO dw.dim_member (member_key, memb_id, memb_name, memb_zip)
        VALUES (%s, -1, 'Unknown', 'Unknown')
    """, (UNKNOWN_KEY,))
    cur.execute("""
        INSERT INTO dw.dim_member (memb_id, memb_name, memb_zip)
        SELECT memb_id,
               COALESCE(NULLIF(INITCAP(TRIM(regexp_replace(memb_name, '\\s+', ' ', 'g'))), ''), 'Unknown'),
               COALESCE(NULLIF(TRIM(memb_zip), ''), 'Unknown')
        FROM (SELECT DISTINCT ON (memb_id) *
              FROM oltp.member
              WHERE memb_id IS NOT NULL
              ORDER BY memb_id) src
        ORDER BY memb_id
    """)
    return cur.rowcount + 1


def transform_dim_membership(cur) -> int:
    cur.execute("""
        INSERT INTO dw.dim_membership (membership_key, mshp_id, mshp_name, mshp_price)
        VALUES (%s, -1, 'Unknown', 0)
    """, (UNKNOWN_KEY,))
    cur.execute("""
        INSERT INTO dw.dim_membership (mshp_id, mshp_name, mshp_price)
        SELECT mshp_id,
               COALESCE(NULLIF(INITCAP(TRIM(mshp_name)), ''), 'Unknown'),
               COALESCE(mshp_price, 0)
        FROM (SELECT DISTINCT ON (mshp_id) *
              FROM oltp.membership
              WHERE mshp_id IS NOT NULL
              ORDER BY mshp_id) src
        ORDER BY mshp_id
    """)
    return cur.rowcount + 1


def transform_dim_pass_category(cur) -> int:
    cur.execute("""
        INSERT INTO dw.dim_pass_category (pass_cat_key, pass_cat_id, cat_name, price)
        VALUES (%s, -1, 'Unknown', 0)
    """, (UNKNOWN_KEY,))
    cur.execute("""
        INSERT INTO dw.dim_pass_category (pass_cat_id, cat_name, price)
        SELECT pass_cat_id,
               COALESCE(NULLIF(INITCAP(TRIM(cat_name)), ''), 'Unknown'),
               COALESCE(price, 0)
        FROM (SELECT DISTINCT ON (pass_cat_id) *
              FROM oltp.pass_category
              WHERE pass_cat_id IS NOT NULL
              ORDER BY pass_cat_id) src
        ORDER BY pass_cat_id
    """)
    return cur.rowcount + 1


def transform_dim_merchandise(cur) -> int:
    cur.execute("""
        INSERT INTO dw.dim_merchandise (merchandise_key, mrch_id, mrch_name, mrch_price)
        VALUES (%s, -1, 'Unknown', 0)
    """, (UNKNOWN_KEY,))
    cur.execute("""
        INSERT INTO dw.dim_merchandise (mrch_id, mrch_name, mrch_price)
        SELECT mrch_id,
               COALESCE(NULLIF(INITCAP(TRIM(mrch_name)), ''), 'Unknown'),
               COALESCE(mrch_price, 0)
        FROM (SELECT DISTINCT ON (mrch_id) *
              FROM oltp.merchandise
              WHERE mrch_id IS NOT NULL
              ORDER BY mrch_id) src
        ORDER BY mrch_id
    """)
    return cur.rowcount + 1


# ---------------------------------------------------------------- 6d
def transform_fact_merchandise_sales(cur) -> int:
    cur.execute("""
        INSERT INTO dw.fact_merchandise_sales
            (date_key, member_key, merchandise_key, st_id,
             quantity, unit_price, sales_amount)
        SELECT to_char(st.st_date, 'YYYYMMDD')::int,
               COALESCE(dm.member_key, %(unk)s),
               COALESCE(dmr.merchandise_key, %(unk)s),
               sv.st_id,
               sv.quantity,
               COALESCE(dmr.mrch_price, 0),
               sv.quantity * COALESCE(dmr.mrch_price, 0)
        FROM oltp.sold_via sv
        JOIN oltp.sale_transact st       ON st.st_id   = sv.st_id
        LEFT JOIN dw.dim_member dm       ON dm.memb_id = st.memb_id
        LEFT JOIN dw.dim_merchandise dmr ON dmr.mrch_id = sv.mrch_id
        ORDER BY sv.st_id, sv.mrch_id
    """, {"unk": UNKNOWN_KEY})
    return cur.rowcount


def transform_fact_pass_sales(cur) -> int:
    cur.execute("""
        INSERT INTO dw.fact_pass_sales
            (date_key, member_key, pass_cat_key, pass_id, pass_amount)
        SELECT to_char(p.pass_date, 'YYYYMMDD')::int,
               COALESCE(dm.member_key, %(unk)s),
               COALESCE(dpc.pass_cat_key, %(unk)s),
               p.pass_id,
               COALESCE(dpc.price, 0)
        FROM oltp.one_day_pass p
        LEFT JOIN dw.dim_member dm         ON dm.memb_id = p.memb_id
        LEFT JOIN dw.dim_pass_category dpc ON dpc.pass_cat_id = p.pass_cat_id
        ORDER BY p.pass_id
    """, {"unk": UNKNOWN_KEY})
    return cur.rowcount


def transform_fact_membership_payment(cur) -> int:
    cur.execute("""
        INSERT INTO dw.fact_membership_payment
            (date_key, member_key, membership_key, payment_amount)
        SELECT to_char(p.pay_date, 'YYYYMMDD')::int,
               COALESCE(dm.member_key, %(unk)s),
               COALESCE(dms.membership_key, %(unk)s),
               COALESCE(dms.mshp_price, 0)
        FROM oltp.pays p
        LEFT JOIN dw.dim_member dm      ON dm.memb_id = p.memb_id
        LEFT JOIN dw.dim_membership dms ON dms.mshp_id = p.mshp_id
        ORDER BY p.pay_date, p.memb_id, p.mshp_id
    """, {"unk": UNKNOWN_KEY})
    return cur.rowcount


# ---------------------------------------------------------------- 6e
def log_unknown_members(cur) -> None:
    """Catat berapa baris fakta yang diarahkan ke member Unknown."""
    checks = [
        ("fact_merchandise_sales", "member_key"),
        ("fact_merchandise_sales", "merchandise_key"),
        ("fact_pass_sales", "member_key"),
        ("fact_pass_sales", "pass_cat_key"),
        ("fact_membership_payment", "member_key"),
        ("fact_membership_payment", "membership_key"),
    ]
    for table, col in checks:
        cur.execute(f"SELECT COUNT(*) FROM dw.{table} WHERE {col} = %s", (UNKNOWN_KEY,))
        n = cur.fetchone()[0]
        log.info("unknown: %s.%s = %d baris", table, col, n)


def verify_transform(cur) -> None:
    """Pengecekan 6e: tidak ada FK NULL/yatim dan jumlah baris fakta sesuai OLTP."""
    expected = {}
    cur.execute("""SELECT COUNT(*) FROM oltp.sold_via sv
                   JOIN oltp.sale_transact st ON st.st_id = sv.st_id""")
    expected["fact_merchandise_sales"] = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM oltp.one_day_pass")
    expected["fact_pass_sales"] = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM oltp.pays")
    expected["fact_membership_payment"] = cur.fetchone()[0]

    for table, exp in expected.items():
        cur.execute(f"SELECT COUNT(*) FROM dw.{table}")
        actual = cur.fetchone()[0]
        if actual != exp:
            raise TransformError(f"{table}: baris={actual}, harapan={exp}")

    fk_checks = {
        "fact_merchandise_sales": [("date_key", "dim_date", "date_key"),
                                   ("member_key", "dim_member", "member_key"),
                                   ("merchandise_key", "dim_merchandise", "merchandise_key")],
        "fact_pass_sales": [("date_key", "dim_date", "date_key"),
                            ("member_key", "dim_member", "member_key"),
                            ("pass_cat_key", "dim_pass_category", "pass_cat_key")],
        "fact_membership_payment": [("date_key", "dim_date", "date_key"),
                                    ("member_key", "dim_member", "member_key"),
                                    ("membership_key", "dim_membership", "membership_key")],
    }
    for fact, fks in fk_checks.items():
        for col, dim, dim_col in fks:
            cur.execute(f"""SELECT COUNT(*) FROM dw.{fact} f
                            LEFT JOIN dw.{dim} d ON d.{dim_col} = f.{col}
                            WHERE f.{col} IS NULL OR d.{dim_col} IS NULL""")
            bad = cur.fetchone()[0]
            if bad:
                raise TransformError(f"{fact}.{col}: {bad} baris NULL/yatim")
    log.info("verifikasi transform: OK")


# ---------------------------------------------------------------- runner
def run_transform() -> dict:
    log.info("=== TRANSFORM START ===")
    conn = get_connection("STAGING_DB")
    summary = {}
    try:
        with conn.cursor() as cur:
            prepare(cur)

            # Urutan wajib: date -> dimensi lain -> fakta
            steps = [
                ("dim_date", transform_dim_date),
                ("dim_member", transform_dim_member),
                ("dim_membership", transform_dim_membership),
                ("dim_pass_category", transform_dim_pass_category),
                ("dim_merchandise", transform_dim_merchandise),
                ("fact_merchandise_sales", transform_fact_merchandise_sales),
                ("fact_pass_sales", transform_fact_pass_sales),
                ("fact_membership_payment", transform_fact_membership_payment),
            ]
            for name, func in steps:
                start = time.time()
                rows = func(cur)
                summary[name] = rows
                log.info("table=dw.%s | rows_inserted=%d | duration=%.2fs",
                         name, rows, time.time() - start)

            log_unknown_members(cur)
            verify_transform(cur)

        conn.commit()
        log.info("=== TRANSFORM SUCCESS ===")
        return summary
    except Exception:
        conn.rollback()
        log.exception("=== TRANSFORM FAILED, di-rollback ===")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    setup_logging()
    run_transform()