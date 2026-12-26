"""Data-quality checks over the loaded warehouse. Prints a table and exits non-zero on failure."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "warehouse.db"


def main() -> int:
    con = sqlite3.connect(DB)
    q = lambda s, *a: con.execute(s, a).fetchall()
    one = lambda s, *a: con.execute(s, a).fetchone()[0]
    problems = []

    print("== table row counts")
    for t in ("dim_year", "dim_certificate", "dim_stream", "dim_system", "dim_faculty",
              "dim_university", "dim_source", "fact_cutoff", "etl_run", "etl_reject"):
        print(f"   {t:16} {one(f'select count(*) from {t}'):>7}")

    print("== facts per certificate and stream")
    for code, stream, n in q("""select c.code, st.code, count(*) from fact_cutoff f
            join dim_system sy on sy.system_id=f.system_id
            join dim_stream st on st.stream_id=sy.stream_id
            join dim_certificate c on c.certificate_id=st.certificate_id
            group by 1,2 order by 1,2"""):
        print(f"   {code:24} {stream:12} {n:>6}")

    print("== facts per university type")
    for t, n in q("""select u.university_type, count(*) from fact_cutoff f
                     join dim_university u on u.university_id=f.university_id
                     group by 1 order by 2 desc"""):
        print(f"   {t:12} {n:>6}")

    print("== rejects")
    for reason, n in q("select reason, count(*) from etl_reject group by 1"):
        print(f"   {reason:28} {n:>4}")
    if one("select count(*) from etl_reject") == 0:
        print("   none")

    checks = []
    # 1. score / percentage agreement
    worst = one("""select coalesce(max(abs(min_pct - round(100.0*min_score/sy.total_marks,2))),0)
                   from fact_cutoff f join dim_system sy on sy.system_id=f.system_id
                   where f.min_score is not null and sy.total_marks is not null""")
    checks.append(("score and percentage agree (max diff)", worst, worst <= 0.011))
    # 2. percentage in range
    out = one("select count(*) from fact_cutoff where min_pct <= 0 or min_pct > 100")
    checks.append(("percentages within 0-100", out, out == 0))
    # 3. score within total marks
    out = one("""select count(*) from fact_cutoff f join dim_system sy on sy.system_id=f.system_id
                 where f.min_score is not null and f.min_score > sy.total_marks""")
    checks.append(("no score above the year total", out, out == 0))
    # 4. duplicate facts on the natural key
    out = one("""select count(*) from (select source_id,row_no,system_id,count(*) c
                 from fact_cutoff group by 1,2,3 having c>1)""")
    checks.append(("no duplicate rows for one published line", out, out == 0))
    # 5. conflicting values for the same faculty/university/stream/year
    out = one("""select count(*) from (select year,system_id,faculty_id,university_id,admission_mode,count(distinct min_pct) c
                 from fact_cutoff group by 1,2,3,4,5 having c>1)""")
    checks.append(("same faculty/university/stream with one value", out, out == 0))
    if out:
        problems.append(f"{out} groups carry more than one value for the same faculty/university/stream")
    # 6. every fact has a source with a URL
    out = one("""select count(*) from fact_cutoff f join dim_source s on s.source_id=f.source_id
                 where s.url is null or s.url = ''""")
    checks.append(("every row carries its source URL", out, out == 0))
    # 7. unmatched institutions
    out = one("select count(*) from dim_university where university_type = 'غير محدد'")
    checks.append(("institutions matched to a type", out, out == 0))
    # 8. year coverage per certificate
    for code, years in q("""select c.code, count(distinct f.year) from fact_cutoff f
            join dim_system sy on sy.system_id=f.system_id
            join dim_stream st on st.stream_id=sy.stream_id
            join dim_certificate c on c.certificate_id=st.certificate_id group by 1"""):
        print(f"   years covered in {code:24} {years}")

    print("== checks")
    for name, value, ok in checks:
        print(f"   [{'ok ' if ok else 'FAIL'}] {name:52} {value}")
        if not ok:
            problems.append(name)

    print("== notes")
    print(f"   governorates on universities: {one('select count(distinct governorate_ar) from dim_university where governorate_ar is not null')}")
    print(f"   faculties: {one('select count(*) from dim_faculty')} in {one('select count(distinct family) from dim_faculty')} families")
    print(f"   sources: {one('select count(*) from dim_source')}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
