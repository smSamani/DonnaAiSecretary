import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.agent.jobhunter_agent import JobHunterAgent
from app.agent.request import AgentRequest

async def main():
    print("--- Running: Agent Route Smoke Check ---")
    try:
        agent = JobHunterAgent()
        
        req = AgentRequest(
            user_id="debug_user",
            chat_id="debug_chat",
            message_id="debug_msg",
            text="smoke test message",
        )
        
        # We don't need real DB or graphs for a basic router test
        # We just want to see if the agent can handle a request without exploding.
        res = await agent.handle(req)
        
        if res is not None:
            print("SUCCESS: Agent handles request successfully.")
            print(f"Agent response success status: {res.success}")
        else:
            print("FAILED: Agent returned None.")
            sys.exit(1)
            
    except Exception as e:
        print(f"FAILED: Agent route smoke check threw exception: {e}")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
