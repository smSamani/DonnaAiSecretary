import os
import tempfile
import unittest
import datetime

try:
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine, AsyncSession
    from langgraph.checkpoint.memory import MemorySaver

    from app.agent.jobhunter_agent import JobHunterAgent
    from app.agent.request import AgentRequest
    from app.db.models import Base, PendingClarification, Reminder
    from app.db.repositories import PendingClarificationRepository, ReminderRepository
    from app.ai.donna_planner import DonnaPlanner
    from app.graphs.reminder_action_graph import create_reminder_action_graph
    from app.graphs.reminder_graph import create_reminder_graph
    from app.graphs.workflow_runner import WorkflowRunner
    from app.tools.reminder_actions import ReminderActionTool
    from app.tools.create_reminder import CreateReminderTool

    E2E_AVAILABLE = True
except ImportError:
    E2E_AVAILABLE = False


@unittest.skipUnless(E2E_AVAILABLE, "Missing e2e dependencies")
class TestReminderClarificationResume(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.tmp.name, "pending-reminders.db")
        self.engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
        self.factory = async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        graph = create_reminder_graph(
            CreateReminderTool(self.factory),
            checkpointer=MemorySaver(),
        )
        action_graph = create_reminder_action_graph(
            ReminderActionTool(self.factory),
            checkpointer=MemorySaver(),
        )
        self.agent = JobHunterAgent(
            create_reminder_runner=WorkflowRunner(graph),
            reminder_action_runner=WorkflowRunner(action_graph),
            session_factory=self.factory,
            donna_planner=DonnaPlanner(),
            use_donna_graph=False,
        )

    async def asyncTearDown(self):
        await self.engine.dispose()
        self.tmp.cleanup()

    async def _active_pending(self):
        async with self.factory() as session:
            return await PendingClarificationRepository(session).get_active_for_chat("u1", "c1")

    async def _pending_for_thread(self, thread_id):
        async with self.factory() as session:
            return await PendingClarificationRepository(session).get_latest_for_thread("u1", "c1", thread_id)

    async def _reminder_count(self):
        async with self.factory() as session:
            result = await session.execute(select(func.count()).select_from(Reminder))
            return result.scalar_one()

    async def _reminder_tasks(self):
        async with self.factory() as session:
            result = await session.execute(select(Reminder.task))
            return result.scalars().all()

    async def _seed_reminder(self, task="Test callback reminder"):
        async with self.factory() as session:
            async with session.begin():
                reminder = await ReminderRepository(session).create_reminder(
                    task=task,
                    reminder_at=datetime.datetime.now(datetime.timezone.utc),
                )
                return str(reminder.id)

    async def _start_missing_time_flow(self):
        first = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="m1",
                text="Remind me to call Steel Door",
            )
        )
        self.assertEqual(first.metadata.get("interrupt_type"), "missing_reminder_time")
        self.assertNotIn("Needs clarification", first.message)

        pending = await self._active_pending()
        self.assertIsNotNone(pending)
        self.assertEqual(pending.interrupt_type, "missing_reminder_time")

        second = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="m2",
                text="tomorrow at 10",
            )
        )
        self.assertEqual(second.metadata.get("interrupt_type"), "reminder_confirmation")
        self.assertNotIn("Needs clarification", second.message)

        pending = await self._active_pending()
        self.assertIsNotNone(pending)
        self.assertEqual(pending.interrupt_type, "reminder_confirmation")
        return second.metadata["thread_id"]

    async def test_pending_reminder_confirm_creates_reminder_and_completes_pending(self):
        thread_id = await self._start_missing_time_flow()

        result = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="callback-1",
                text="yes",
                input_type="callback",
                metadata={
                    "resume_thread_id": thread_id,
                    "resume_intent": "create_reminder",
                    "pending_callback_action": "confirm",
                },
            )
        )

        self.assertTrue(result.success)
        self.assertNotIn("Needs clarification", result.message)
        self.assertIn("Reminder set", result.message)
        self.assertEqual(await self._reminder_count(), 1)
        self.assertIsNone(await self._active_pending())

        closed = await self._pending_for_thread(thread_id)
        self.assertIsNotNone(closed)
        self.assertEqual(closed.status, "completed")

    async def test_pending_reminder_cancel_marks_cancelled_without_reminder(self):
        thread_id = await self._start_missing_time_flow()

        result = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="callback-2",
                text="cancel",
                input_type="callback",
                metadata={
                    "resume_thread_id": thread_id,
                    "resume_intent": "create_reminder",
                    "pending_callback_action": "cancel",
                },
            )
        )

        self.assertTrue(result.success)
        self.assertEqual(result.message, "Done — I won't set that reminder.")
        self.assertEqual(await self._reminder_count(), 0)

        closed = await self._pending_for_thread(thread_id)
        self.assertIsNotNone(closed)
        self.assertEqual(closed.status, "cancelled")

    async def test_duplicate_confirm_does_not_create_duplicate_reminder(self):
        thread_id = await self._start_missing_time_flow()
        confirm = AgentRequest(
            user_id="u1",
            chat_id="c1",
            message_id="callback-3",
            text="yes",
            input_type="callback",
            metadata={
                "resume_thread_id": thread_id,
                "resume_intent": "create_reminder",
                "pending_callback_action": "confirm",
            },
        )

        first = await self.agent.handle(confirm)
        second = await self.agent.handle(confirm)

        self.assertTrue(first.success)
        self.assertTrue(second.success)
        self.assertEqual(await self._reminder_count(), 1)
        self.assertNotIn("Needs clarification", second.message)

    async def test_confirm_after_cancel_is_safe(self):
        thread_id = await self._start_missing_time_flow()
        cancel = AgentRequest(
            user_id="u1",
            chat_id="c1",
            message_id="callback-4",
            text="cancel",
            input_type="callback",
            metadata={
                "resume_thread_id": thread_id,
                "resume_intent": "create_reminder",
                "pending_callback_action": "cancel",
            },
        )
        confirm = AgentRequest(
            user_id="u1",
            chat_id="c1",
            message_id="callback-4",
            text="yes",
            input_type="callback",
            metadata={
                "resume_thread_id": thread_id,
                "resume_intent": "create_reminder",
                "pending_callback_action": "confirm",
            },
        )

        await self.agent.handle(cancel)
        result = await self.agent.handle(confirm)

        self.assertTrue(result.success)
        self.assertEqual(result.message, "Done — I won't set that reminder.")
        self.assertEqual(await self._reminder_count(), 0)

    async def test_confirm_with_missing_stored_data_returns_natural_prompt(self):
        result = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="callback-5",
                text="yes",
                input_type="callback",
                metadata={
                    "resume_thread_id": "missing-thread",
                    "resume_intent": "create_reminder",
                    "pending_callback_action": "confirm",
                },
            )
        )

        self.assertTrue(result.success)
        self.assertNotIn("Needs clarification", result.message)
        self.assertNotIn("missing_", result.message)

    async def test_finglish_reminder_flow_saves_normalized_task(self):
        first = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="f1",
                text="mishe farda yadam bendazi ke ba sasan beram bashgah",
            )
        )
        self.assertIn("what time", first.message.lower())
        self.assertNotIn("Needs clarification", first.message)

        pending = await self._active_pending()
        self.assertIsNotNone(pending)
        self.assertEqual(pending.extracted_task, "Go to the gym with Sasan")

        second = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="f2",
                text="11:30 sobh",
            )
        )
        self.assertIn("go to the gym with sasan", second.message.lower())
        self.assertNotIn("Needs clarification", second.message)
        self.assertEqual(second.metadata.get("interrupt_type"), "reminder_confirmation")

        result = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="f3",
                text="yes",
                input_type="callback",
                metadata={
                    "resume_thread_id": second.metadata["thread_id"],
                    "resume_intent": "create_reminder",
                    "pending_callback_action": "confirm",
                },
            )
        )

        self.assertTrue(result.success)
        self.assertIn("Reminder set", result.message)
        self.assertEqual(await self._reminder_tasks(), ["Go to the gym with Sasan"])
        self.assertNotIn("mishe farda", result.message)

    async def test_reminder_action_callbacks_are_natural(self):
        reminder_id = await self._seed_reminder()

        done = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="done-callback",
                text="mark done",
                input_type="callback",
                metadata={
                    "callback_domain": "rem",
                    "callback_action": "done",
                    "callback_target_id": reminder_id,
                    "callback_reminder_id": reminder_id,
                },
            )
        )
        self.assertTrue(done.success)
        self.assertIn("Reminder completed", done.message)
        self.assertNotIn("Needs clarification", done.message)

        cancel_id = await self._seed_reminder("Cancel callback reminder")
        cancelled = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="cancel-callback",
                text="cancel reminder",
                input_type="callback",
                metadata={
                    "callback_domain": "rem",
                    "callback_action": "cancel",
                    "callback_target_id": cancel_id,
                    "callback_reminder_id": cancel_id,
                },
            )
        )
        self.assertTrue(cancelled.success)
        self.assertIn("Reminder cancelled", cancelled.message)
        self.assertNotIn("Needs clarification", cancelled.message)

        edit = await self.agent.handle(
            AgentRequest(
                user_id="u1",
                chat_id="c1",
                message_id="edit-callback",
                text="edit time",
                input_type="callback",
                metadata={
                    "callback_domain": "rem",
                    "callback_action": "edit_time",
                    "callback_target_id": cancel_id,
                    "callback_reminder_id": cancel_id,
                },
            )
        )
        self.assertTrue(edit.success)
        self.assertIn("what new time", edit.message.lower())
        self.assertNotIn("Needs clarification", edit.message)


if __name__ == "__main__":
    unittest.main()
