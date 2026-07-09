import pytest

from app.agent.jobhunter_agent import JobHunterAgent
from app.agent.request import AgentRequest


class Config:
    use_donna_graph = True
    use_donna_agent = False
    donna_max_agent_iterations = 4
    gemini_api_keys = []
    embedding_model = "gemini-embedding-2-preview"


class FakeOldHarness:
    async def handle_message(self, **kwargs):
        from app.graphs.donna_graph import DonnaGraphResult

        return DonnaGraphResult(
            state={"action_type": "conversational_response"},
            final_response="old graph",
        )


class FakeNewHarness:
    async def handle_message(self, **kwargs):
        from app.graphs.donna_agent import DonnaAgentResult

        return DonnaAgentResult(
            state={"final_response": "new agent"},
            final_response="new agent",
        )


def request():
    return AgentRequest(user_id="u1", chat_id="c1", message_id="m1", text="hello")


@pytest.mark.asyncio
async def test_flag_off_keeps_existing_donna_graph_path(monkeypatch):
    import app.graphs.donna_graph as donna_graph

    called = {"old": 0}

    def fake_old(**kwargs):
        called["old"] += 1
        return FakeOldHarness()

    monkeypatch.setattr(donna_graph, "create_donna_graph_test_harness", fake_old)
    result = await JobHunterAgent(config=Config(), use_donna_graph=True).handle(request())

    assert result.response_text == "old graph"
    assert called["old"] == 1
    assert result.metadata["donna_graph"] is True
    assert "donna_agent" not in result.metadata


@pytest.mark.asyncio
async def test_flag_on_routes_to_new_donna_agent(monkeypatch):
    import app.graphs.donna_agent as donna_agent

    class AgentConfig(Config):
        use_donna_agent = True

    called = {"new": 0}

    def fake_new(**kwargs):
        called["new"] += 1
        return FakeNewHarness()

    monkeypatch.setattr(donna_agent, "create_donna_agent_harness", fake_new)
    result = await JobHunterAgent(config=AgentConfig(), use_donna_graph=True).handle(request())

    assert result.response_text == "new agent"
    assert called["new"] == 1
    assert result.metadata["donna_agent"] is True
