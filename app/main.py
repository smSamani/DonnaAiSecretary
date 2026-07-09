import asyncio
import contextlib
import logging
from app.config import load_config
from app.db.session import dispose_engine, get_session_factory
from app.graphs.checkpointing import get_checkpoint_saver

# Domain tools
from app.tools.save_application_note import SaveApplicationNoteTool as SaveNoteTool
from app.tools.read_application_memory import ReadApplicationMemoryTool as ReadMemoryTool
from app.tools.create_reminder import CreateReminderTool
from app.tools.reminder_actions import ReminderActionTool
from app.tools.list_inventory import ListOpenApplicationsTool

# Workflows
from app.graphs.save_note_graph import create_save_note_graph
from app.graphs.read_memory_graph import create_read_memory_graph
from app.graphs.reminder_graph import create_reminder_graph
from app.graphs.reminder_action_graph import create_reminder_action_graph
from app.graphs.workflow_runner import WorkflowRunner

# AI / Agent
from app.ai.router import AgentRouter
from app.ai.llm_factory import get_conversational_llm
from app.ai.donna_planner import DonnaPlanner
from app.agent.jobhunter_agent import JobHunterAgent

# Transport
from app.transport.telegram_delivery import TelegramDelivery

# Workers
from app.workers.reminder_delivery import ReminderDeliveryWorker

try:
    from app.transport.telegram_app import TelegramApp
except ImportError:
    TelegramApp = None

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def main():
    if not TelegramApp:
        logger.error("TelegramApp could not be imported. Is aiogram installed?")
        return

    try:
        config = load_config()
    except ValueError as e:
        logger.error(f"Config error: {e}")
        return

    # Engine and session factory are process-wide; each tool call opens its own session.
    session_factory = get_session_factory(config.database_url)
    
    # Tools use the factory to open request-scoped sessions.
    save_note_tool = SaveNoteTool(session_factory)
    read_memory_tool = ReadMemoryTool(session_factory)
    create_reminder_tool = CreateReminderTool(session_factory)
    reminder_action_tool = ReminderActionTool(session_factory)
    list_inventory_tool = ListOpenApplicationsTool(session_factory)

    # Graphs and Runners inside checkpoint scope
    try:
        async with get_checkpoint_saver() as saver:
            save_note_graph = create_save_note_graph(save_note_tool, checkpointer=saver)
            read_memory_graph = create_read_memory_graph(read_memory_tool, checkpointer=saver)
            create_reminder_graph_app = create_reminder_graph(create_reminder_tool, checkpointer=saver, config=config)
            reminder_action_graph_app = create_reminder_action_graph(reminder_action_tool, checkpointer=saver)

            save_note_runner = WorkflowRunner(save_note_graph)
            read_memory_runner = WorkflowRunner(read_memory_graph)
            create_reminder_runner = WorkflowRunner(create_reminder_graph_app)
            reminder_action_runner = WorkflowRunner(reminder_action_graph_app)

            router = AgentRouter(config)
            donna_planner = DonnaPlanner.from_config(config)
            conversational_llm = get_conversational_llm(config)

            agent = JobHunterAgent(
                save_note_runner=save_note_runner,
                read_memory_runner=read_memory_runner,
                create_reminder_runner=create_reminder_runner,
                reminder_action_runner=reminder_action_runner,
                list_inventory_tool=list_inventory_tool,
                router=router,
                donna_planner=donna_planner,
                conversational_llm=conversational_llm,
                session_factory=session_factory,
                config=config,
                donna_graph_checkpointer=saver,
            )

            telegram_app = TelegramApp(
                token=config.telegram_bot_token,
                allowed_user_ids=config.allowed_telegram_user_ids,
                agent=agent,
                agent_timeout_seconds=config.telegram_agent_timeout_seconds,
            )
            # delivery needs bot instance
            delivery = TelegramDelivery(telegram_app.bot)
            telegram_app.delivery = delivery

            # Proactive reminder delivery worker (sends only; never a second poller).
            worker_task = None
            worker = None
            if config.reminder_worker_enabled:
                worker = ReminderDeliveryWorker(
                    session_factory=session_factory,
                    bot=telegram_app.bot,
                    config=config,
                    delivery=delivery,
                )
                worker_task = asyncio.create_task(worker.run_forever())
                logger.info(
                    "Reminder delivery worker started (interval=%ss, batch=%s).",
                    config.reminder_worker_interval_seconds,
                    config.reminder_worker_batch_size,
                )
            else:
                logger.info("Reminder delivery worker disabled (REMINDER_WORKER_ENABLED=false).")

            try:
                await telegram_app.start_polling()
            except (KeyboardInterrupt, SystemExit):
                logger.info("Received exit signal.")
            finally:
                if worker is not None:
                    worker.stop()
                if worker_task is not None:
                    worker_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await worker_task
    finally:
        await dispose_engine()

if __name__ == "__main__":
    asyncio.run(main())
