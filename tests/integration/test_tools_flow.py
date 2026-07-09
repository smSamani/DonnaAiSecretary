import unittest
import asyncio
import os
import tempfile
import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional

try:
    import aiosqlite
    import sqlalchemy
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from app.db.models import Base
    
    from app.tools.save_application_note import SaveApplicationNoteTool, SaveApplicationNoteInput
    from app.tools.read_application_memory import ReadApplicationMemoryTool, ReadApplicationMemoryInput
    from app.tools.create_reminder import CreateReminderTool, CreateReminderInput
    from app.tools.reminder_actions import ReminderActionTool, ReminderActionInput
    from app.tools.list_inventory import (
        ListOpenApplicationsTool, ListOpenApplicationsInput,
        ListRemindersTool, ListRemindersInput
    )
    from app.ai.extraction import ApplicationExtraction
    from app.db.repositories import JobRepository, ReminderRepository, TimelineRepository
    from app.memory.context_resolver import ContextResolution
    DB_TESTING_AVAILABLE = True
except ImportError:
    DB_TESTING_AVAILABLE = False

@unittest.skipUnless(DB_TESTING_AVAILABLE, "SQLAlchemy missing")
class TestToolsFlowIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_async_engine(f"sqlite+aiosqlite:///{os.path.join(self.tmp.name, 'tools-flow.db')}")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )
        self.session = self.factory()

    async def asyncTearDown(self):
        await self.session.close()
        await self.engine.dispose()
        self.tmp.cleanup()

    def save_input(
        self,
        *,
        user_id="u1",
        chat_id="c1",
        message_id="m1",
        company_name: str,
        role_title: Optional[str] = None,
        raw_text: Optional[str] = None,
        next_action: Optional[str] = None,
        location: Optional[str] = None,
        user_strengths: Optional[List[str]] = None,
    ):
        return SaveApplicationNoteInput(
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            raw_text=raw_text or company_name,
            extraction=ApplicationExtraction(
                company_name=company_name,
                confidence=1.0,
                role_title=role_title,
                next_action=next_action,
                location=location,
                user_strengths=user_strengths or [],
            ),
            resolved_context=ContextResolution(company=company_name, source="explicit_message"),
        )

    async def test_save_note_then_read_memory(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        read_tool = ReadApplicationMemoryTool(self.factory)
        
        # Save application note for Driving Test Success Limited.
        save_inp = self.save_input(
            company_name="Driving Test Success Limited",
            role_title="Software Engineer",
            raw_text="Used Python and Django",
            next_action="Follow up",
            location="Remote",
            user_strengths=["Used Python and Django"],
        )
        save_out = await save_tool.execute(save_inp)
        self.assertTrue(save_out.success)
        
        # Read memory for Driving Test Success Limited.
        read_inp = ReadApplicationMemoryInput(
            user_id="u1", chat_id="c1",
            question="What do we know about Driving Test Success Limited?",
            target_company_hint="Driving Test Success Limited",
            include_semantic=True,
        )
        read_out = await read_tool.execute(read_inp)
        self.assertTrue(read_out.success)
        self.assertEqual(read_out.company_name, "Driving Test Success Limited")
        self.assertEqual(read_out.facts["location"], "Remote")
        self.assertIn("Used Python and Django", str(read_out.semantic_context))

    async def test_save_note_then_create_reminder(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        rem_tool = CreateReminderTool(self.factory)
        
        # Save Steel Door job.
        save_inp = self.save_input(company_name="Steel Door")
        save_out = await save_tool.execute(save_inp)
        self.assertTrue(save_out.success)
        
        # We need to simulate active context for reminder by inserting timeline
        timeline_repo = TimelineRepository(self.session)
        await timeline_repo.record_turn(
            user_id="u1", chat_id="c1", message_id="m1", turn_type="save",
            related_job_id=uuid.UUID(save_out.job_id)
        )
        await self.session.commit()
        
        # Create reminder linked to Steel Door.
        rem_inp = CreateReminderInput(
            user_id="u1", chat_id="c1", message_id="m2",
            task="Call them",
            time_text="2026-07-07T10:00:00+00:00",
            target_company_hint="Steel Door",
        )
        rem_out = await rem_tool.execute(rem_inp)
        self.assertTrue(rem_out.success)
        self.assertEqual(str(rem_out.job_id), str(save_out.job_id))

    async def test_create_reminder_then_mark_done(self):
        rem_tool = CreateReminderTool(self.factory)
        act_tool = ReminderActionTool(self.factory)
        
        rem_inp = CreateReminderInput(
            user_id="u1", chat_id="c1", message_id="m1",
            task="Some task",
            time_text="2026-07-07T10:00:00+00:00",
        )
        rem_out = await rem_tool.execute(rem_inp)
        
        act_inp = ReminderActionInput(
            user_id="u1", chat_id="c1", message_id="m2",
            action_type="mark_done",
            callback_reminder_id=rem_out.reminder_id
        )
        act_out = await act_tool.execute(act_inp)
        self.assertTrue(act_out.success)
        self.assertEqual(act_out.action_performed, "mark_done")

    async def test_list_inventory(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        await save_tool.execute(self.save_input(company_name="Co1"))
        
        rem_tool = CreateReminderTool(self.factory)
        await rem_tool.execute(CreateReminderInput("u1", "c1", "m2", task="Task", time_text="2026-07-07T10:00:00+00:00"))
        
        list_jobs = ListOpenApplicationsTool(self.factory)
        jobs_out = await list_jobs.execute(ListOpenApplicationsInput(user_id="u1"))
        self.assertTrue(jobs_out.success)
        self.assertEqual(len(jobs_out.jobs), 1)
        
        list_rems = ListRemindersTool(self.factory)
        rems_out = await list_rems.execute(ListRemindersInput(user_id="u1"))
        self.assertTrue(rems_out.success)
        self.assertEqual(len(rems_out.reminders), 1)

    async def test_wrong_company_prevention(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        timeline_repo = TimelineRepository(self.session)
        
        # Active context = Steel Door.
        j1 = await save_tool.execute(self.save_input(company_name="Steel Door"))
        await timeline_repo.record_turn(
            user_id="u1", chat_id="c1", message_id="m1", turn_type="save", related_job_id=uuid.UUID(j1.job_id)
        )
        await self.session.commit()
        
        # Input company = Driving Test Success Limited.
        j2 = await save_tool.execute(self.save_input(message_id="m2", company_name="Driving Test Success Limited"))
        
        self.assertNotEqual(str(j1.job_id), str(j2.job_id))
        
        repo = JobRepository(self.session)
        j2_db = await repo.find_by_company_name("Driving Test Success Limited")
        self.assertEqual(len(j2_db), 1)

    async def test_duplicate_write_prevention(self):
        save_tool = SaveApplicationNoteTool(self.factory)
        
        inp = self.save_input(company_name="Dupe Company")
        out1 = await save_tool.execute(inp)
        out2 = await save_tool.execute(inp)
        
        self.assertTrue(out1.success)
        self.assertTrue(out2.success)
        
        repo = JobRepository(self.session)
        db_jobs = await repo.find_by_company_name("Dupe Company")
        self.assertEqual(len(db_jobs), 1)

if __name__ == '__main__':
    unittest.main()
