import unittest
import os
import asyncio

try:
    from app.db.session import get_engine, get_session_factory, get_db_session, dispose_engine
    SESSION_AVAILABLE = True
except ImportError:
    SESSION_AVAILABLE = False

@unittest.skipUnless(SESSION_AVAILABLE, "SQLAlchemy not installed yet.")
class TestDatabaseSession(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not SESSION_AVAILABLE:
            return
        # Reset globals before each test
        import app.db.session as session_module
        session_module._engine = None
        session_module._session_factory = None

    async def asyncTearDown(self):
        if SESSION_AVAILABLE:
            await dispose_engine()

    async def test_get_engine_missing_url(self):
        with self.assertRaises(ValueError):
            get_engine("")

    async def test_get_engine_creates_singleton(self):
        try:
            import aiosqlite
            engine1 = get_engine("sqlite:///:memory:")
            engine2 = get_engine("sqlite:///:memory:")
            self.assertIs(engine1, engine2)
        except ImportError:
            self.skipTest("SQLAlchemy async drivers missing")
        
    async def test_get_session_factory(self):
        try:
            import aiosqlite
            factory = get_session_factory("sqlite:///:memory:")
            self.assertIsNotNone(factory)
        except ImportError:
            self.skipTest("SQLAlchemy async drivers missing")
        
    async def test_db_session_context_manager(self):
        try:
            import aiosqlite
        except ImportError:
            self.skipTest("aiosqlite not installed, skipping session integration test.")
            
        url = "sqlite:///:memory:"
        async with get_db_session(url) as session:
            self.assertIsNotNone(session)
            self.assertTrue(session.is_active)

if __name__ == '__main__':
    unittest.main()
