"""Fresh file-backed DB for task tests on workers without PostgreSQL IPC.
Only translates the SQL dialect used by these tests. Production schema, repository, approval
preview and task transitions are exercised. Real PostgreSQL tests own locking/pgvector coverage.
"""
import contextlib
import datetime as dt
import json
from pathlib import Path
import re
import sqlite3
from uuid import UUID

from psycopg.types.json import Jsonb
from donna.repository import Repository


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

sqlite3.register_converter('uuid', lambda v: UUID(v.decode()))
sqlite3.register_converter('uuid_array', lambda v: [UUID(x) for x in json.loads(v)])
sqlite3.register_converter('jsonb', json.loads)
for name, typ in [('date', dt.date), ('time', dt.time), ('timestamptz', dt.datetime)]:
    sqlite3.register_converter(name, lambda v, typ=typ: typ.fromisoformat(v.decode()))
    sqlite3.register_adapter(typ, lambda v: v.isoformat())
sqlite3.register_adapter(UUID, str)
sqlite3.register_adapter(list, lambda x: json.dumps(x, default=str))
sqlite3.register_adapter(Jsonb, lambda x: json.dumps(x.obj, default=str))


class Conn:
    def __init__(self, db):
        self.db = db

    def execute(self, sql, args=()):
        if 'pg_advisory_xact_lock' in sql:
            return self.db.execute('SELECT 1')  # not a PostgreSQL concurrency test
        sql = re.sub(r'=ANY\(%s(?:::\w+(?:\[\])?)?\)', ' IN (SELECT value FROM json_each(%s))', sql)
        sql = sql.replace("now()-make_interval(mins=>%s::int)", "datetime(now(), '-' || %s || ' minutes')")
        sql = re.sub(r'::\w+(?:\[\])?', '', sql)
        sql = sql.replace(' FOR UPDATE','').replace('greatest(', 'max(').replace('%s', '?')
        return self.db.execute(sql, args)

    @contextlib.contextmanager
    def transaction(self):
        self.db.execute('SAVEPOINT nested_write')
        try:
            yield
        except BaseException:
            self.db.execute('ROLLBACK TO nested_write')
            raise
        finally:
            self.db.execute('RELEASE nested_write')


class EmbeddedRepository(Repository):
    @contextlib.contextmanager
    def conn(self):
        db = sqlite3.connect(self.dsn, detect_types=sqlite3.PARSE_DECLTYPES)
        db.row_factory = lambda cur, row: dict(zip((f[0] for f in cur.description), row))
        db.create_function('now', 0, now)
        db.create_function('expires', 0, lambda: (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=30)).isoformat())
        db.execute('PRAGMA foreign_keys = ON')
        try:
            with db:
                yield Conn(db)
        finally:
            db.close()

def fresh_repository(tmp_path):
    repo = EmbeddedRepository(str(tmp_path/'fresh.sqlite'))
    ddl = (Path(__file__).resolve().parents[1] / 'donna' / 'schema.sql').read_text()
    ddl = re.sub(r'--[^\n]*', '', ddl).replace('uuid[]', 'uuid_array')
    with repo.conn() as c:
        for statement in ddl.split(';'):
            statement = statement.strip()
            if not (statement.startswith('CREATE TABLE') or ' ADD COLUMN IF NOT EXISTS ' in statement):
                continue
            statement = statement.replace(' ADD COLUMN IF NOT EXISTS ', ' ADD COLUMN ')
            statement = statement.replace("DEFAULT now()+interval '30 minutes'", 'DEFAULT (expires())')
            statement = statement.replace('DEFAULT now()', 'DEFAULT (now())')
            c.db.execute(statement)
    return repo
