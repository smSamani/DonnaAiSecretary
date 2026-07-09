import asyncio
import logging
import os
from app.config import load_config
from app.ai.llm_factory import get_conversational_llm
from langchain_core.messages import SystemMessage, HumanMessage

logging.basicConfig(level=logging.INFO)

async def main():
    try:
        config = load_config()
        print(f"Loaded config. Provider: {config.llm_provider}, Model: {config.llm_model_final}")
        print(f"Gemini API Keys count: {len(config.gemini_api_keys)}")
        
        llm = get_conversational_llm(config)
        messages = [
            SystemMessage(content="You are a helpful assistant."),
            HumanMessage(content="Say one short sentence confirming you are online.")
        ]
        
        try:
            if hasattr(llm, "ainvoke"):
                response = await llm.ainvoke(messages)
                print(f"LLM Response: {response.content}")
            else:
                response = await llm.arun(messages)
                print(f"LLM Response (arun): {response}")
        except Exception as e:
            print(f"LLM call failed with error type: {type(e)}")
            print(f"Error message: {str(e)}")
    except Exception as e:
        print(f"Setup failed: {type(e)} - {str(e)}")

if __name__ == "__main__":
    asyncio.run(main())
