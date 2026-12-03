import os,pytest
from donna.repository import Repository
from donna.types import Scope
from uuid import uuid4
@pytest.fixture
def repo():
    dsn=os.getenv('DONNA_TEST_DATABASE_URL')
    if not dsn or 'donna_v2_test' not in dsn:pytest.skip('Set DONNA_TEST_DATABASE_URL to an isolated donna_v2_test database')
    r=Repository(dsn);r.initialize()
    # This disposable database is dedicated to the test process. Each test must
    # start with empty state, particularly global workers that claim due reminders.
    with r.conn() as c:
        from psycopg import sql
        names=c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()
        if names:
            c.execute(sql.SQL("TRUNCATE {} CASCADE").format(sql.SQL(",").join(sql.Identifier(n["tablename"]) for n in names)))
    return r
@pytest.fixture
def scope():return Scope(owner=str(uuid4()),chat='test')
