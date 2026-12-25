import os

os.environ["DATABASE_URL"] = "postgresql+psycopg://postgres:@127.0.0.1:52544/postgres"
os.environ["APP_ENV"] = "development"

from sqlalchemy import create_engine, text

e = create_engine(os.environ["DATABASE_URL"])
with e.connect() as c:
    print("tables:", [r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public' order by 1"))])
    print("appt indexes:", [r[0] for r in c.execute(text("select indexname from pg_indexes where schemaname='public' and tablename='appointments' order by 1"))])
    print("doc types:", c.execute(text("select column_name,data_type from information_schema.columns where table_name='medical_documents' and column_name in ('data','extracted_text') order by 1")).all())
    print("appt types:", c.execute(text("select column_name,data_type from information_schema.columns where table_name='appointments' and column_name in ('date','time','created_at') order by 1")).all())
    print("migrations:", c.execute(text("select version_num from alembic_version")).all())
    print("sequences:", c.execute(text("select sequencename from pg_sequences where schemaname='public' order by 1")).all())