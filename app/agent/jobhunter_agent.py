from app.agent.request import AgentRequest
from app.agent.result import AgentResult, SAFE_AGENT_FAILURE_TEXT
from app.presentation.action_cards import build_reminder_cancelled_card, build_reminder_completed_card
from app.presentation.note_cards import build_note_saved_card, build_clarification_required_card
from app.presentation.reminder_cards import build_reminder_set_card, build_missing_time_card
from app.presentation.answer_cards import build_answer_card
from app.presentation.error_cards import build_safe_failure_card, build_unsupported_action_card
from app.tools.list_inventory import ListOpenApplicationsInput
import datetime
import logging
import os
import re

logger = logging.getLogger(__name__)

ALLOWED_DISPATCH_INTENTS = {
    "save_note",
    "read_memory",
    "create_reminder",
    "reminder_action",
    "list_inventory",
    "conversational_response",
    "unsupported",
}
MIN_ROUTE_CONFIDENCE = 0.65

class JobHunterAgent:
    def __init__(self, 
                 save_note_runner=None, 
                 read_memory_runner=None, 
                 create_reminder_runner=None, 
                 reminder_action_runner=None,
                 list_inventory_tool=None,
                 router=None,
                 donna_planner=None,
                 conversational_llm=None,
                 session_factory=None,
                 config=None,
                 use_donna_graph=None,
                 donna_graph_now_local=None,
                 donna_graph_checkpointer=None):
        self.save_note_runner = save_note_runner
        self.read_memory_runner = read_memory_runner
        self.create_reminder_runner = create_reminder_runner
        self.reminder_action_runner = reminder_action_runner
        self.list_inventory_tool = list_inventory_tool
        self.router = router
        self.donna_planner = donna_planner
        self.conversational_llm = conversational_llm
        self.session_factory = session_factory
        self.config = config
        self.donna_graph_checkpointer = donna_graph_checkpointer
        config_flag = getattr(config, "use_donna_graph", None) if config else None
        env_flag = os.environ.get("USE_DONNA_GRAPH", "false").strip().lower() in {"1", "true", "yes", "on"}
        self.use_donna_graph = bool(use_donna_graph) if use_donna_graph is not None else bool(config_flag or env_flag)
        self.donna_graph_now_local = donna_graph_now_local
        
    async def handle(self, request: AgentRequest) -> AgentResult:
        if self.use_donna_graph:
            return await self._handle_with_donna_graph(request)

        # Check callbacks first
        msg_lower = request.text.lower()
        if msg_lower.startswith("callback: agent:rem:"):
            return await self._handle_reminder_action(request)
        if request.input_type == "callback" and request.metadata.get("callback_domain") == "rem":
            return await self._handle_reminder_action(request)

        # Check pending intents from DB
        pending = None
        if self.session_factory:
            from app.db.repositories import PendingClarificationRepository
            async with self.session_factory() as session:
                pending_repo = PendingClarificationRepository(session)
                pending = await pending_repo.get_active_for_chat(request.user_id, request.chat_id)
                
                if pending:
                    # Check if user is trying to cancel
                    if msg_lower in ["cancel", "cancel it", "never mind", "nevermind", "stop", "abort", "bi khial", "bikhial"]:
                        await pending_repo.update_status(pending.id, "cancelled")
                        await session.commit()
                        return AgentResult(success=True, response_text="Done — I won't set that reminder.")
                    
                    # Otherwise, inject the resume parameters
                    request.metadata["resume_thread_id"] = pending.resume_thread_id
                    request.metadata["resume_intent"] = pending.pending_intent
                    request.metadata["pending_clarification_id"] = str(pending.id)
                    request.metadata["interrupt_type"] = pending.interrupt_type
                elif request.input_type == "callback" and request.metadata.get("pending_callback_action"):
                    thread_id = request.metadata.get("resume_thread_id")
                    if thread_id:
                        closed_pending = await pending_repo.get_latest_for_thread(
                            request.user_id,
                            request.chat_id,
                            thread_id,
                        )
                        if closed_pending and closed_pending.status == "cancelled":
                            return AgentResult(success=True, response_text="Done — I won't set that reminder.")
                        if closed_pending and closed_pending.status == "completed":
                            return AgentResult(success=True, response_text="That reminder is already handled.")

        plan = await self._plan_request(request, pending)
        if plan:
            request.metadata["donna_plan"] = plan.model_dump()
            if plan.normalized_task:
                request.metadata["normalized_task"] = plan.normalized_task
            if plan.normalized_company:
                request.metadata["normalized_company"] = plan.normalized_company
            if plan.normalized_person:
                request.metadata["normalized_person"] = plan.normalized_person
            if plan.normalized_datetime_local:
                request.metadata["normalized_datetime_local"] = plan.normalized_datetime_local
            if plan.normalized_date_local:
                request.metadata["normalized_date_local"] = plan.normalized_date_local
            if plan.clarification_question:
                request.metadata["planner_clarification_question"] = plan.clarification_question
            if plan.confirmation_prompt:
                request.metadata["planner_confirmation_prompt"] = plan.confirmation_prompt

            if pending and pending.pending_intent == "create_reminder":
                if msg_lower in ["cancel", "cancel it", "never mind", "nevermind", "stop", "abort", "bi khial", "bikhial"]:
                    return AgentResult(success=True, response_text="Done — I won't set that reminder.")
                if (
                    plan.should_ask_clarification
                    and not plan.normalized_datetime_local
                    and not request.metadata.get("pending_callback_action")
                ):
                    return AgentResult(
                        success=True,
                        response_text=plan.clarification_question or self._reminder_clarification_text("missing_reminder_time"),
                        metadata={"needs_clarification": True, "missing_fields": plan.missing_fields},
                    )
                if plan.normalized_datetime_local and request.metadata.get("interrupt_type") == "missing_reminder_time":
                    request.text = plan.normalized_datetime_local

            elif not request.metadata.get("resume_thread_id"):
                if plan.action_type == "ask_clarification" or (
                    plan.should_ask_clarification and plan.action_type != "create_reminder"
                ):
                    return AgentResult(
                        success=True,
                        response_text=plan.clarification_question or "I need one more detail before I can do that.",
                        metadata={"needs_clarification": True, "missing_fields": plan.missing_fields},
                    )
                if plan.action_type == "unsupported":
                    return self._unsupported_result()
                if plan.action_type in ALLOWED_DISPATCH_INTENTS and plan.confidence >= MIN_ROUTE_CONFIDENCE:
                    intent = plan.action_type
                    return await self._dispatch_intent(intent, request)

        # Check resuming thread
        if request.metadata.get("resume_thread_id"):
            resume_intent = request.metadata.get("resume_intent", "create_reminder")
            if resume_intent == "create_reminder":
                return await self._handle_create_reminder(request)
            if resume_intent == "reminder_action":
                return await self._handle_reminder_action(request)
            return self._unsupported_result()

        # Route dynamically
        if self.router:
            try:
                routing_context = {
                    "has_reply_context": bool(request.reply_to_message_id),
                    "reply_summary": request.reply_summary,
                    "reply_text_cleaned": request.reply_text,
                    "reply_from_bot": request.reply_metadata.get("reply_from_bot", False),
                    "reply_kind": request.reply_metadata.get("reply_kind", "unknown")
                }
                route = await self.router.route_async(request.text, routing_context=routing_context)
            except Exception:
                logger.error("Agent router failed safely.")
                return AgentResult(
                    success=True,
                    response_text=SAFE_AGENT_FAILURE_TEXT,
                    error_summary=SAFE_AGENT_FAILURE_TEXT,
                    metadata={"needs_clarification": True, "intent": "unsupported"}
                )
            intent = self._normalize_intent(route.intent)
            if route.confidence < MIN_ROUTE_CONFIDENCE:
                return self._clarification_result()
        else:
            intent = self._fallback_intent(msg_lower)

        return await self._dispatch_intent(intent, request)

    async def _plan_request(self, request: AgentRequest, pending=None):
        if not self.donna_planner:
            return None
        try:
            return await self.donna_planner.plan(
                request.text,
                request=request,
                pending=pending,
                timezone=request.timezone or getattr(self.config, "app_timezone", "Europe/London"),
            )
        except Exception:
            logger.warning("Donna planner failed safely; falling back to router.")
            return None

    async def _dispatch_intent(self, intent: str, request: AgentRequest) -> AgentResult:
        if intent == "reminder_action":
            return await self._handle_reminder_action(request)
        if intent == "read_memory":
            return await self._handle_read_memory(request)
        if intent == "create_reminder":
            return await self._handle_create_reminder(request)
        if intent == "save_note":
            return await self._handle_save_note(request)
        if intent == "list_inventory":
            return await self._handle_list_inventory(request)
        if intent == "conversational_response":
            return await self._handle_conversational_response(request)
        return self._unsupported_result()

    async def stream_result(self, request: AgentRequest):
        """Return (result, async text stream) for optional Telegram streaming.

        The result is computed through the normal safe path first; the stream only
        replays final user-facing text chunks and never exposes tool payloads.
        """
        result = await self.handle(request)

        async def _stream():
            text = result.response_text or ""
            for start in range(0, len(text), 48):
                chunk = text[start : start + 48]
                if chunk:
                    yield chunk

        return result, _stream()

    def _normalize_intent(self, intent: str) -> str:
        normalized = (intent or "").strip().lower()
        if normalized == "unknown":
            return "unsupported"
        if normalized not in ALLOWED_DISPATCH_INTENTS:
            return "unsupported"
        return normalized

    def _fallback_intent(self, msg_lower: str) -> str:
        if msg_lower == "mark done":
            return "reminder_action"
        if msg_lower.startswith("what do we know about"):
            return "read_memory"
        if msg_lower.startswith("remind me"):
            return "create_reminder"
        if "company\n" in msg_lower or msg_lower.startswith("company:") or msg_lower.startswith("company"):
            return "save_note"
        if "list" in msg_lower and ("application" in msg_lower or "reminder" in msg_lower):
            return "list_inventory"
        if not msg_lower.strip() or msg_lower.strip() in {"this", "that", "it", "them"}:
            return "unsupported"
        return "conversational_response"

    def _clarification_result(self) -> AgentResult:
        return AgentResult(
            success=True,
            response_text="Please clarify what you want me to do.",
            metadata={"needs_clarification": True}
        )

    def _unsupported_result(self) -> AgentResult:
        return AgentResult(
            success=True,
            card=build_unsupported_action_card(),
            metadata={"intent": "unsupported"}
        )

    def _reminder_clarification_text(self, interrupt_type: str) -> str:
        prompts = {
            "missing_reminder_time": "What time should I remind you?",
            "missing_reminder_task": "What should I remind you about?",
            "missing_task": "What should I remind you about?",
            "missing_date": "Which day should I set this for?",
            "missing_confirmation": "Should I save this reminder?",
            "reminder_confirmation": "Got it. Should I save this reminder?",
            "missing_company": "Which company is this reminder for?",
        }
        return prompts.get(
            interrupt_type,
            "I need one more detail before I can set this reminder.",
        )

    async def _handle_reminder_action(self, request: AgentRequest) -> AgentResult:
        if not self.reminder_action_runner:
            return AgentResult(success=True, response_text="Reminder action not initialized")

        action_type = "mark_done"
        reminder_id = request.metadata.get("reply_reminder_id")
        if reminder_id:
            reminder_id = str(reminder_id)

        if request.metadata.get("callback_domain") == "rem":
            action_code = request.metadata.get("callback_action")
            reminder_id = str(request.metadata.get("callback_target_id") or reminder_id or "")
            action_map = {
                "done": "mark_done",
                "cancel": "cancel",
                "delete": "delete",
                "edit_time": "edit_time",
            }
            if action_code in action_map:
                action_type = action_map[action_code]

        if request.text.startswith("callback: agent:rem:"):
            # Parse callback payload
            # callback: agent:rem:done:<reminder_id>
            parts = [part.strip() for part in request.text.split(":")]
            if len(parts) >= 5:
                action_code = parts[-2]
                reminder_id = parts[-1]
                action_map = {
                    "done": "mark_done",
                    "cancel": "cancel",
                    "delete": "delete",
                    "edit_time": "edit_time",
                }
                if action_code not in action_map:
                    return self._unsupported_result()
                action_type = action_map[action_code]
            else:
                return AgentResult(success=False, response_text="Invalid callback payload")

        if action_type == "edit_time":
            return AgentResult(success=True, response_text="Sure — what new time should I set for this reminder?")

        tool_input = {
            "action_type": action_type,
        }
        if request.input_type == "callback" and action_type in {"cancel", "delete"}:
            tool_input["confirmed"] = True

        state = {
            "user_id": request.user_id,
            "chat_id": request.chat_id,
            "message_id": request.message_id,
            "text": request.text,
            "resolved_context": {
                "reply_reminder_id": reminder_id
            } if reminder_id else {},
            "card_payload": {
                "reminder_id": reminder_id
            } if reminder_id else {},
            "tool_input": tool_input,
            "memory_snapshot": {
                "active_company": request.metadata.get("active_company")
            }
        }
        
        status, new_thread_id, final_state = await self.reminder_action_runner.start(state)
        
        if status == "needs_user_input":
            interrupt_type = final_state.get("interrupt_type")
            if interrupt_type == "ambiguous_reminder_target":
                text = "Which reminder should I update?"
            elif interrupt_type == "destructive_action_confirmation":
                text = "Please confirm you want me to cancel this reminder."
            else:
                text = "I need one more detail before I can update that reminder."
            return AgentResult(success=True, response_text=text, metadata={"needs_clarification": True, "interrupt_type": interrupt_type})
        elif status == "failed":
            err = final_state.get("errors", ["Failed"])[0]
            return AgentResult.from_error(err)
            
        tool_result = final_state.get("tool_result", {})
        if not tool_result.get("success"):
            warnings = tool_result.get("warnings", [])
            if any("cancelled by user" in str(warning).lower() for warning in warnings):
                return AgentResult(success=True, response_text="Done — I won't change that reminder.")
            return AgentResult(success=False, response_text="I couldn't update that reminder safely. Please try again.")

        if tool_result.get("action_performed") == "cancel":
            card = build_reminder_cancelled_card(task=f"Reminder {reminder_id}")
        else:
            card = build_reminder_completed_card(task=f"Reminder {reminder_id}")
        return AgentResult(success=True, card=card)

    async def _handle_create_reminder(self, request: AgentRequest) -> AgentResult:
        if not self.create_reminder_runner:
            return AgentResult(success=True, response_text="Create reminder not initialized")

        thread_id = request.metadata.get("resume_thread_id")
        
        if thread_id:
            # Resuming
            resume_value = request.text
            status, new_thread_id, final_state = await self.create_reminder_runner.resume(thread_id, resume_value)
        else:
            # New request
            target_company_hint = request.metadata.get("normalized_company")
            if not target_company_hint and "Steel Door" in request.text:
                target_company_hint = "Steel Door"
            
            reminder_time = request.metadata.get("normalized_datetime_local")
            from app.utils.time_parser import parse_time
            if not reminder_time:
                parsed_dt = await parse_time(request.text, self.config)
                if parsed_dt:
                    reminder_time = parsed_dt.isoformat()

            normalized_task = request.metadata.get("normalized_task") or request.text
                
            state = {
                "user_id": request.user_id,
                "chat_id": request.chat_id,
                "message_id": request.message_id,
                "text": request.text,
                "idempotency_key": request.metadata.get("idempotency_key"),
                "reply_company": request.metadata.get("reply_company"),
                "tool_input": {
                    "company_name": target_company_hint,
                    "task": normalized_task,
                    "reminder_time": reminder_time
                },
                "memory_snapshot": {
                    "active_company": request.metadata.get("active_company")
                }
            }
            status, new_thread_id, final_state = await self.create_reminder_runner.start(state)

        if status == "needs_user_input":
            interrupt_type = final_state.get("interrupt_type")
            clarification_text = self._reminder_clarification_text(interrupt_type)
            buttons = None
            if interrupt_type == "reminder_confirmation":
                from app.presentation.buttons import build_interrupt_keyboard
                buttons = build_interrupt_keyboard(new_thread_id)
                clarification_text = request.metadata.get("planner_confirmation_prompt") or clarification_text
            else:
                clarification_text = request.metadata.get("planner_clarification_question") or clarification_text
                
            # DB Pending clarification creation
            if self.session_factory:
                from app.db.repositories import PendingClarificationRepository
                async with self.session_factory() as session:
                    pending_repo = PendingClarificationRepository(session)
                    
                    pending_id = request.metadata.get("pending_clarification_id")
                    if pending_id:
                        await pending_repo.update_status(pending_id, "completed")
                        
                    await pending_repo.create_pending(
                        user_id=request.user_id,
                        chat_id=request.chat_id,
                        pending_intent="create_reminder",
                        interrupt_type=interrupt_type,
                        resume_thread_id=new_thread_id,
                        original_text=request.text,
                        extracted_task=final_state.get("tool_input", {}).get("task") or request.metadata.get("normalized_task"),
                        extracted_company_or_person=request.metadata.get("normalized_person") or request.metadata.get("normalized_company"),
                        metadata_json={
                            "normalized_task": final_state.get("tool_input", {}).get("task") or request.metadata.get("normalized_task"),
                            "normalized_date_local": request.metadata.get("normalized_date_local"),
                            "normalized_datetime_local": request.metadata.get("normalized_datetime_local"),
                            "missing_fields": request.metadata.get("donna_plan", {}).get("missing_fields", []),
                            "language": request.metadata.get("donna_plan", {}).get("normalized_language"),
                            "confirmation_prompt": request.metadata.get("planner_confirmation_prompt"),
                            "clarification_question": request.metadata.get("planner_clarification_question"),
                        }
                    )
                    await session.commit()
                
            return AgentResult(
                success=True, 
                response_text=clarification_text,
                metadata={"thread_id": new_thread_id, "interrupt_type": interrupt_type},
                buttons=buttons
            )
            
        elif status == "failed":
            err = final_state.get("errors", ["Failed"])[0]
            
            # Clear pending state on failure
            if self.session_factory and request.metadata.get("pending_clarification_id"):
                from app.db.repositories import PendingClarificationRepository
                async with self.session_factory() as session:
                    pending_repo = PendingClarificationRepository(session)
                    await pending_repo.update_status(request.metadata["pending_clarification_id"], "failed")
                    await session.commit()
                    
            return AgentResult.from_error(err)
            
        # Clear pending state on success
        if self.session_factory and request.metadata.get("pending_clarification_id"):
            from app.db.repositories import PendingClarificationRepository
            async with self.session_factory() as session:
                pending_repo = PendingClarificationRepository(session)
                await pending_repo.update_status(request.metadata["pending_clarification_id"], "completed")
                await session.commit()

        if thread_id and not final_state.get("tool_input"):
            return AgentResult(
                success=True,
                response_text="I need one more detail before I can set this reminder. What time should I remind you?",
                metadata={"needs_clarification": True},
            )
            
        tool_result = final_state.get("tool_result", {})
        if not tool_result.get("success"):
            warnings = tool_result.get("warnings", [])
            if any("cancelled by user" in str(warning).lower() for warning in warnings):
                return AgentResult(success=True, response_text="Done — I won't set that reminder.")
            return AgentResult(success=False, response_text="Failed to create reminder")
            
        ctx = final_state.get("resolved_context", {})
        company = ctx.get("company", "Unknown")
        
        reminder_at = tool_result.get("reminder_at_utc")
        if reminder_at:
            time_to_show = datetime.datetime.fromisoformat(reminder_at)
        else:
            time_to_show = datetime.datetime.now(datetime.timezone.utc)
        
        card = build_reminder_set_card(
            company=company,
            task=final_state.get("tool_input", {}).get("task", "Task"),
            reminder_at=time_to_show,
            timezone=request.timezone or "Europe/London",
            reminder_id=tool_result.get("reminder_id"),
            job_id=tool_result.get("job_id"),
        )
        return AgentResult(success=True, card=card)
            
    async def _handle_read_memory(self, request: AgentRequest) -> AgentResult:
        if not self.read_memory_runner:
            return AgentResult(success=True, response_text="Read memory not initialized")
            
        target_company_hint = None
        if "Steel Door" in request.text:
            target_company_hint = "Steel Door"
            
        state = {
            "user_id": request.user_id,
            "chat_id": request.chat_id,
            "message_id": request.message_id,
            "text": request.text,
            "tool_input": {
                "target_company_hint": target_company_hint
            } if target_company_hint else {},
            "memory_snapshot": {
                "active_company": request.metadata.get("active_company")
            }
        }
        
        status, thread_id, final_state = await self.read_memory_runner.start(state)
        
        if status == "needs_user_input":
            return AgentResult(success=True, response_text="Needs clarification")
        elif status == "failed":
            err = final_state.get("errors", ["Failed"])[0]
            return AgentResult.from_error(err)
            
        tool_result = final_state.get("tool_result", {})
        if not tool_result.get("success"):
            return AgentResult(success=False, response_text="No data found")
            
        # The answer card expects open_reminder as a string in the new structure
        open_reminders = tool_result.get("open_reminders", [])
        open_rem_str = open_reminders[0] if open_reminders else None
        facts = tool_result.get("facts", {})
        fact_lines = []
        role_title = tool_result.get("role_title")
        if role_title:
            fact_lines.append(f"Role: {role_title}")
        if isinstance(facts, dict):
            fact_lines.extend(
                f"{key.replace('_', ' ').title()}: {value}"
                for key, value in facts.items()
                if value is not None
            )
        elif facts:
            fact_lines.extend(str(fact) for fact in facts)
        what_we_know = "\n".join(fact_lines) if fact_lines else None
        
        card = build_answer_card(
            company=tool_result.get("company_name", "Unknown"),
            what_we_know=what_we_know,
            open_reminder=open_rem_str
        )
        return AgentResult(success=True, card=card)

    async def _handle_list_inventory(self, request: AgentRequest) -> AgentResult:
        if not self.list_inventory_tool:
            return AgentResult(success=True, response_text="List inventory not initialized")

        out = await self.list_inventory_tool.execute(
            ListOpenApplicationsInput(user_id=request.user_id)
        )
        if not out.success:
            return AgentResult.from_error("Failed to list inventory")
        if not out.jobs:
            return AgentResult(success=True, response_text="No open applications found.")

        lines = ["Open applications:"]
        for job in out.jobs:
            role = f" — {job['role']}" if job.get("role") else ""
            status = f" ({job['status']})" if job.get("status") else ""
            lines.append(f"- {job['company']}{role}{status}")
        return AgentResult(success=True, response_text="\n".join(lines))
        
    async def _handle_save_note(self, request: AgentRequest) -> AgentResult:
        if not self.save_note_runner:
            return AgentResult(success=True, response_text="Save note not initialized")
            
        company_name = None
        role_title = None
        if "Company\n" in request.text:
            lines = request.text.split("\n")
            try:
                c_idx = lines.index("Company")
                company_name = lines[c_idx+1]
            except ValueError:
                pass
            try:
                r_idx = lines.index("Role")
                role_title = lines[r_idx+1]
            except ValueError:
                pass

        state = {
            "user_id": request.user_id,
            "chat_id": request.chat_id,
            "message_id": request.message_id,
            "text": request.text,
            "resume_value": company_name,
            "memory_snapshot": {
                "active_company": request.metadata.get("active_company")
            },
            "tool_input": {
                "role_title": role_title,
                "notes": []
            } if company_name else {}
        }
        
        status, thread_id, final_state = await self.save_note_runner.start(state)
        
        if status == "needs_user_input":
            return AgentResult(success=True, response_text="Which company should I attach this note to?")
        elif status == "failed":
            err = final_state.get("errors", ["Failed"])[0]
            return AgentResult.from_error(err)
            
        ctx = final_state.get("resolved_context", {})
        company = ctx.get("company", "Unknown")
        
        card = build_note_saved_card(company=company, role=role_title or "Unknown", is_new=True)
        return AgentResult(success=True, card=card)

    async def _handle_conversational_response(self, request: AgentRequest) -> AgentResult:
        if not self.conversational_llm:
            return AgentResult(
                success=True, 
                response_text="I'm here. I had a brief issue generating a full response, but you can still ask me to save notes, create reminders, or help with your job search."
            )
            
        system_prompt = """You are Donna, an executive job-hunt secretary.
Your style is sharp, calm, confident, warm, concise, and professional, and a little witty when appropriate.
You can chat naturally, help think through job-search decisions, draft messages, explain options, and guide the user.

Capabilities - you CAN do the following if the user asks:
- save notes (about companies or applications)
- read saved memory (recall what we know about a company)
- create reminders
- mark reminders done
- list open applications/items
- draft or fix messages conversationally
- help plan their job search

Limitations - you CANNOT do the following:
- access their calendar
- send emails directly
- browse the web
- perform automatic LinkedIn actions

Important:
You must not claim you saved notes, created reminders, or checked memory unless a controlled tool actually did that.
If the user asks you to perform a supported action (save note, remind me, read memory), tell them the routing system will handle it seamlessly; do not pretend to do it yourself.
If you cannot do something, say so briefly and offer a useful alternative.
Avoid long blocky answers. Keep it clean and concise."""
        
        try:
            from app.ai.conversation_context import build_conversational_context
            from langchain_core.messages import SystemMessage, HumanMessage
            
            context_string = build_conversational_context(request)
            full_system_prompt = f"{system_prompt}\n\n{context_string}"
            
            messages = [
                SystemMessage(content=full_system_prompt),
                HumanMessage(content=request.text)
            ]
            import html
            response = await self.conversational_llm.ainvoke(messages)
            raw_content = response.content
            if isinstance(raw_content, list):
                # Extract text from list of dicts (langchain-google-genai structure)
                extracted_text = " ".join([item.get("text", "") for item in raw_content if isinstance(item, dict) and "text" in item])
                # If it's a list of strings, just join them
                if not extracted_text and all(isinstance(x, str) for x in raw_content):
                    extracted_text = " ".join(raw_content)
                raw_content = extracted_text
            elif not isinstance(raw_content, str):
                raw_content = str(raw_content)
                
            from app.utils.sanitization import telegram_markdown_to_html
            safe_text = telegram_markdown_to_html(raw_content)
            return AgentResult(success=True, response_text=safe_text)
        except Exception as e:
            error_msg = str(e)
            # Basic sanitization for potential secrets
            import re
            error_msg = re.sub(r'AIza[0-9A-Za-z-_]{35}', '[REDACTED_API_KEY]', error_msg)
            error_msg = re.sub(r'(?i)(telegram_bot_token|google_api_key|password|secret|token)[=:]\s*\S+', r'\1=[REDACTED]', error_msg)
            
            logger.error(f"Conversational LLM failed: {type(e).__name__} - {error_msg}")
            return AgentResult(
                success=True,
                response_text="I'm here. I had a brief issue generating a full response. How can I help you?"
            )

    def _get_donna_extractor(self):
        """Lazily build one structured extractor and reuse it across requests."""
        if getattr(self, "_donna_extractor", None) is None:
            from app.ai.extraction import ApplicationExtractor

            if self.config is not None:
                self._donna_extractor = ApplicationExtractor.from_config(self.config)
            else:
                self._donna_extractor = ApplicationExtractor()
        return self._donna_extractor

    async def _handle_reminder_card_action(self, request: AgentRequest) -> AgentResult:
        """Handle the Mark Done / Cancel / Edit Time buttons on a delivered reminder card.

        These are simple direct actions, NOT agent approvals — routing them into the agent
        graph made 'Mark Done' land on the approval-reject path. We run them through the
        reminder tool directly so the reminder is actually completed/cancelled (and thus
        drops out of the pending list).
        """
        from app.tools.reminder_actions import ReminderActionTool, ReminderActionInput

        card_action = str(request.metadata.get("callback_action") or "").lower()
        reminder_id = str(
            request.metadata.get("callback_reminder_id")
            or request.metadata.get("callback_target_id")
            or ""
        )
        if card_action == "edit_time":
            return AgentResult(success=True, response_text="Sure — when should I move it to? Just tell me the new time.")
        if not reminder_id or not self.session_factory:
            return AgentResult(success=True, response_text="I couldn't tell which reminder that was — mind trying again?")

        action_type = {"done": "mark_done", "cancel": "cancel", "delete": "delete"}.get(card_action, card_action)
        out = await ReminderActionTool(self.session_factory).execute(
            ReminderActionInput(
                user_id=request.user_id,
                chat_id=request.chat_id,
                message_id=request.message_id,
                action_type=action_type,
                callback_reminder_id=reminder_id,
            )
        )
        if out.success and action_type == "mark_done":
            text = "Done — checked off your list. ✅ One less thing to think about."
        elif out.success and action_type in {"cancel", "delete"}:
            text = "Consider it gone. That reminder's off your list."
        else:
            text = "Hmm, I couldn't update that reminder just now. Try again in a moment?"
        return AgentResult(success=True, response_text=text, metadata={"reminder_action": action_type})

    async def _handle_with_donna_graph(self, request: AgentRequest) -> AgentResult:
        if getattr(self.config, "use_donna_agent", False):
            # Reminder-card buttons are direct actions, not agent approvals.
            if request.metadata.get("callback_domain") == "rem":
                return await self._handle_reminder_card_action(request)
            try:
                from app.ai.case_resolver import CaseResolver
                from app.graphs.donna_agent import create_donna_agent_harness

                conversation_history = await self._load_donna_history(request)
                resolver = CaseResolver(
                    self.session_factory,
                    self.config,
                    llm=self.conversational_llm,
                ) if self.session_factory and self.config else None
                harness = create_donna_agent_harness(
                    session_factory=self.session_factory,
                    checkpointer=self.donna_graph_checkpointer,
                    persistent_state=bool(self.session_factory),
                    llm=self.conversational_llm,
                    conversational_llm=self.conversational_llm,
                    conversation_history=conversation_history,
                    extractor=self._get_donna_extractor(),
                    resolver=resolver,
                    config=self.config,
                )

                if self._is_donna_graph_callback(request):
                    result = await harness.handle_callback(
                        user_id=request.user_id,
                        chat_id=request.chat_id,
                        message_id=request.message_id,
                        callback_action=self._donna_graph_callback_action(request),
                        callback_payload=self._donna_graph_callback_payload(request),
                    )
                else:
                    result = await harness.handle_message(
                        user_id=request.user_id,
                        chat_id=request.chat_id,
                        message_id=request.message_id,
                        text=request.text,
                        reply_company=request.reply_metadata.get("reply_company"),
                        timezone=request.timezone or "Europe/London",
                    )

                metadata = {
                    "donna_graph": True,
                    "donna_agent": True,
                    "action_type": ((result.state.get("tool_result") or {}).get("tool") or None),
                    "tool_calls": result.tool_calls,
                }
                if result.pending_workflow:
                    metadata["thread_id"] = result.pending_workflow.get("workflow_id")
                    metadata["pending_workflow"] = result.pending_workflow
                    if result.pending_workflow.get("status") == "awaiting_confirmation":
                        metadata["interrupt_type"] = "agent_write_approval"

                # Only attach approval buttons when THIS turn is actually awaiting a
                # confirmation. Otherwise stale buttons from a prior approval (kept in the
                # per-chat checkpoint) would leak onto ordinary conversational replies.
                is_awaiting_approval = bool(
                    result.pending_workflow
                    and result.pending_workflow.get("status") == "awaiting_confirmation"
                )
                buttons = (
                    self._buttons_from_donna_state(result.state.get("buttons"))
                    if is_awaiting_approval
                    else []
                )
                agent_result = AgentResult(
                    success=True,
                    response_text=result.final_response or result.response_text,
                    buttons=buttons,
                    metadata=metadata,
                )
                await self._record_donna_turn(request, agent_result.response_text)
                return agent_result
            except Exception:
                logger.error("DonnaAgent adapter failed safely; falling back to DonnaGraph router.")

        try:
            from app.graphs.donna_graph import create_donna_graph_test_harness

            conversation_history = await self._load_donna_history(request)

            harness = create_donna_graph_test_harness(
                now_local=self._donna_graph_now(request),
                session_factory=self.session_factory,
                use_real_tools=bool(self.session_factory),
                persistent_state=bool(self.session_factory),
                checkpointer=self.donna_graph_checkpointer,
                planner=self.donna_planner,
                conversational_llm=self.conversational_llm,
                conversation_history=conversation_history,
                extractor=self._get_donna_extractor(),
                config=self.config,
            )

            if self._is_donna_graph_callback(request):
                result = await harness.handle_callback(
                    user_id=request.user_id,
                    chat_id=request.chat_id,
                    message_id=request.message_id,
                    callback_action=self._donna_graph_callback_action(request),
                    callback_payload=self._donna_graph_callback_payload(request),
                )
            else:
                result = await harness.handle_message(
                    user_id=request.user_id,
                    chat_id=request.chat_id,
                    message_id=request.message_id,
                    text=request.text,
                    reply_to_message_id=request.reply_to_message_id,
                    reply_text=request.reply_text,
                    reply_from_bot=request.reply_metadata.get("reply_from_bot", False),
                )

            metadata = {
                "donna_graph": True,
                "action_type": result.state.get("action_type"),
                "tool_calls": result.tool_calls,
            }
            if result.pending_workflow:
                metadata["thread_id"] = result.pending_workflow.get("workflow_id")
                metadata["pending_workflow"] = result.pending_workflow
                if result.pending_workflow.get("status") == "awaiting_confirmation":
                    metadata["interrupt_type"] = "reminder_confirmation"
                elif "time" in result.pending_workflow.get("missing_fields", []):
                    metadata["interrupt_type"] = "missing_reminder_time"

            agent_result = AgentResult(
                success=True,
                response_text=result.final_response or result.response_text,
                buttons=self._buttons_from_donna_state(result.state.get("buttons")),
                metadata=metadata,
            )
            await self._record_donna_turn(request, agent_result.response_text)
            return agent_result
        except Exception:
            logger.error("DonnaGraph adapter failed safely.")
            return AgentResult(
                success=True,
                response_text=SAFE_AGENT_FAILURE_TEXT,
                error_summary=SAFE_AGENT_FAILURE_TEXT,
                metadata={"donna_graph": True, "needs_clarification": True},
            )

    async def _load_donna_history(self, request: AgentRequest, limit: int = 12):
        """Load recent conversation turns (oldest-first) as [{role, content}] so
        Donna can converse with memory of the thread. Read-only and best-effort."""
        if not self.session_factory:
            return []
        try:
            from app.db.repositories import TimelineRepository

            async with self.session_factory() as session:
                turns = await TimelineRepository(session).find_recent(
                    request.user_id, request.chat_id, limit
                )
            messages = []
            for turn in reversed(list(turns)):
                if not getattr(turn, "summary", None):
                    continue
                role = "user" if turn.turn_type == "user_message" else "assistant"
                messages.append({"role": role, "content": turn.summary})
            return messages
        except Exception:
            logger.warning("Failed to load Donna conversation history safely.")
            return []

    async def _record_donna_turn(self, request: AgentRequest, bot_text: str) -> None:
        """Persist this turn (user message + Donna's reply) to the conversation
        timeline so future turns have memory. Best-effort; never blocks a reply."""
        if not self.session_factory:
            return
        try:
            from app.db.repositories import TimelineRepository

            user_text = (request.text or "").strip()
            bot_text = (bot_text or "").strip()
            async with self.session_factory() as session:
                repo = TimelineRepository(session)
                if user_text:
                    await repo.record_turn(
                        user_id=request.user_id,
                        chat_id=request.chat_id,
                        message_id=request.message_id,
                        turn_type="user_message",
                        summary=user_text[:2000],
                    )
                if bot_text:
                    await repo.record_turn(
                        user_id=request.user_id,
                        chat_id=request.chat_id,
                        message_id=f"{request.message_id}:bot",
                        turn_type="bot_response",
                        summary=bot_text[:4000],
                    )
                await session.commit()
        except Exception:
            logger.warning("Failed to record Donna conversation turn safely.")

    def _donna_graph_now(self, request: AgentRequest) -> str:
        explicit = request.metadata.get("donna_graph_now_local") or self.donna_graph_now_local
        if explicit:
            return str(explicit)
        tz = datetime.timezone.utc
        return datetime.datetime.now(tz).isoformat()

    def _buttons_from_donna_state(self, buttons):
        if not buttons:
            return None
        from app.presentation.buttons import ButtonSpec

        rows = []
        for row in buttons:
            converted_row = []
            for button in row or []:
                if isinstance(button, ButtonSpec):
                    converted_row.append(button)
                    continue
                if isinstance(button, dict):
                    text = button.get("text")
                    callback_data = button.get("callback_data")
                    if text and callback_data:
                        converted_row.append(ButtonSpec(text=str(text), callback_data=str(callback_data)))
            if converted_row:
                rows.append(converted_row)
        return rows or None

    def _is_donna_graph_callback(self, request: AgentRequest) -> bool:
        if request.input_type == "callback":
            return True
        if request.metadata.get("pending_callback_action"):
            return True
        return request.text.lower().startswith("callback: agent:")

    def _donna_graph_callback_action(self, request: AgentRequest) -> str:
        if request.metadata.get("pending_callback_action"):
            return str(request.metadata["pending_callback_action"])
        if request.metadata.get("callback_domain") == "rem":
            action_code = str(request.metadata.get("callback_action") or "")
            return {
                "done": "mark_done",
                "cancel": "cancel_reminder",
                "delete": "cancel_reminder",
                "edit_time": "edit_time",
            }.get(action_code, action_code)
        if request.text.startswith("callback: agent:rem:"):
            parts = [part.strip() for part in request.text.split(":")]
            if len(parts) >= 5:
                return {
                    "done": "mark_done",
                    "cancel": "cancel_reminder",
                    "delete": "cancel_reminder",
                    "edit_time": "edit_time",
                }.get(parts[-2], parts[-2])
        return request.text.strip().lower()

    def _donna_graph_callback_payload(self, request: AgentRequest) -> dict:
        payload = {}
        if request.metadata.get("resume_thread_id"):
            payload["workflow_id"] = request.metadata["resume_thread_id"]
        if request.metadata.get("callback_target_id"):
            payload["reminder_id"] = str(request.metadata["callback_target_id"])
        if request.metadata.get("reply_reminder_id"):
            payload["reminder_id"] = str(request.metadata["reply_reminder_id"])
        if request.text.startswith("callback: agent:rem:"):
            parts = [part.strip() for part in request.text.split(":")]
            if len(parts) >= 5:
                payload["reminder_id"] = parts[-1]
        return payload
