import asyncio
from app.config import load_config
from app.ai.router import AgentRouter

async def main():
    config = load_config()
    router = AgentRouter(config)
    
    messages = [
        "Please remind me tomorrow at 10 to call Steel Door.",
        "What do we know about the Apple recruiter?",
        "I just had a great call with Sarah from Meta. She said they are hiring.",
        "Mark done",
        "Hi there, who are you?"
    ]
    
    for msg in messages:
        res = await router.route_async(msg)
        print(f"Message: {msg}")
        print(f"Intent: {res.intent} (Confidence: {res.confidence})\n")

if __name__ == "__main__":
    asyncio.run(main())
