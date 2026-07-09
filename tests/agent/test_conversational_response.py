import pytest
from app.agent.jobhunter_agent import JobHunterAgent
from app.agent.request import AgentRequest
from langchain_core.messages import AIMessage

class DummyConversationalLLM:
    def __init__(self, response_text="Test response", fail=False):
        self.response_text = response_text
        self.fail = fail

    async def ainvoke(self, messages):
        if self.fail:
            raise Exception("Simulated LLM failure")
        return AIMessage(content=self.response_text)

@pytest.mark.asyncio
async def test_conversational_response_success():
    llm = DummyConversationalLLM(response_text="Hello! I am Donna. How can I help you?")
    agent = JobHunterAgent(conversational_llm=llm)
    
    request = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m1",
        text="how are you?",
        metadata={"active_company": "Acme Corp"}
    )
    
    result = await agent._handle_conversational_response(request)
    
    assert result.success is True
    assert result.response_text == "Hello! I am Donna. How can I help you?"

@pytest.mark.asyncio
async def test_conversational_response_escapes_html():
    llm = DummyConversationalLLM(response_text="Let me know if you need <this> or &that.")
    agent = JobHunterAgent(conversational_llm=llm)
    
    request = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m1",
        text="what do you need?"
    )
    
    result = await agent._handle_conversational_response(request)
    
    assert result.success is True
    assert result.response_text == "Let me know if you need &lt;this&gt; or &amp;that."

@pytest.mark.asyncio
async def test_conversational_response_fallback():
    llm = DummyConversationalLLM(fail=True)
    agent = JobHunterAgent(conversational_llm=llm)
    
    request = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m1",
        text="help me plan"
    )
    
    result = await agent._handle_conversational_response(request)
    
    assert result.success is True
    assert "I had a brief issue generating a full response" in result.response_text

@pytest.mark.asyncio
async def test_conversational_response_no_llm():
    agent = JobHunterAgent(conversational_llm=None)
    request = AgentRequest(
        user_id="u1", chat_id="c1", message_id="m1",
        text="salam"
    )
    result = await agent._handle_conversational_response(request)
    assert result.success is True
    assert "I had a brief issue generating a full response" in result.response_text
