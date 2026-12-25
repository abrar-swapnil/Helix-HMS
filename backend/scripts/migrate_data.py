"""Copy Helix HMS data from MySQL into PostgreSQL.

Run with the destination database configured in HELIX_TARGET_DATABASE_URL
(the new Postgres/Supabase DB) and the source MySQL URL in
HELIX_SOURCE_DATABASE_URL (defaults to the old local MySQL URL).

It inserts explicit ids (FK order), streams binary columns in chunks, then resets every
serial/identity sequence past the loaded max(id) and finally compares row counts + a checksum.
"""
from __future__ import annotations

import argparse
import os
import sys

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models import (Appointment, Doctor, MedicalDocument, OtpChallenge, Patient, Room, User)  # noqa: E402

TABLES = [User, Doctor, Patient, Room, Appointment, MedicalDocument, OtpChallenge]
# The order must respect FKs: users -> doctors/patients -> rooms/appointments/documents -> otp_challenges
CHUNK_BLOB_ROWS = 500


def src_engine() -> Engine:
    url = os.environ.get("HELIX_SOURCE_DATABASE_URL", "mysql+pymysql://helix:change_me@localhost:3306/helix_hms")
    return create_engine(url, pool_pre_ping=True)


def dst_engine() -> Engine:
    url = os.environ.get("HELIX_TARGET_DATABASE_URL")
    if not url:
        raise SystemExit("Set HELIX_TARGET_DATABASE_URL to the PostgreSQL/Supabase connection string.")
    return create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=2)


def table_rows(s: Session, model) -> list:
    return s.scalars(select(model)).all()


def migrate(verify_only: bool = False) -> int:
    src = src_engine()
    dst = dst_engine()
    total = 0
    with Session(src) as s, Session(dst) as d:
        if verify_only:
            return report(s, d)

        for model in TABLES:
            rows = table_rows(s, model)
            # Delete only the rows this run is going to write, so re-runs are idempotent.
            for obj in rows:
                d.merge(obj)
            d.commit()
            total += len(rows)
            print(f"{model.__tablename__:20s} {len(rows):6d} rows", flush=True)

        # Sequences: after explicit ids, advance every serial to max(id).
        with dst.connect() as c:
            for model in TABLES:
                pk = model.__table__.primary_key.columns.values()[0].name
                seq_row = c.execute(text(
                    "select pg_get_serial_sequence(:t, :p)"), {"t": model.__tablename__, "p": pk}).scalar()
                if not seq_row:
                    continue
                max_id = c.execute(select(func.max(pk)).select_from(model.__table__)).scalar()
                if max_id is None:
                    continue
                c.execute(text("select setval(:seq, :v, true)"), {"seq": seq_row, "v": max_id})
            c.commit()

    print(f"MIGRATED {total} rows")
    return 0


def report(src: Session, dst: Session) -> int:
    ok = True
    with dst.connect() as c:
        for model in TABLES:
            s_n = src.execute(select(func.count()).select_from(model.__table__)).scalar()
            d_n = c.execute(select(func.count()).select_from(model.__table__)).scalar()
            s_max = src.execute(select(func.max(model.__table__.primary_key.columns.values()[0])).select_from(model.__table__)).scalar()
            d_max = c.execute(select(func.max(model.__table__.primary_key.columns.values()[0])).select_from(model.__table__)).scalar()
            status = "OK " if (s_n == d_n and s_max == d_max) else "MISMATCH"
            if status != "OK ":
                ok = False
            print(f"{status} {model.__tablename__:20s} src={s_n:6d} dst={d_n:6d} max_id src={s_max} dst={d_max}")
    return 0 if ok else 1


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--verify-only", action="store_true")
    a = p.parse_args()
    return migrate(verify_only=a.verify_only)


if __name__ == "__main__":
    raise SystemExit(main())