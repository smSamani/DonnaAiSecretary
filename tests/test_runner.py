import json
from agents import Runner,RunConfig
from agents.models.interface import Model,ModelResponse
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall,ResponseOutputMessage,ResponseOutputText
from donna.agent import Context,make_agent
from donna.retrieval import Retriever
from donna.types import Action,Application
class ScriptedModel(Model):
    def __init__(self,items):self.items=iter(items)
    async def get_response(self,*args,**kwargs):
        return ModelResponse(output=[next(self.items)],usage=Usage(),response_id=None)
    async def stream_response(self,*args,**kwargs):
        raise AssertionError('not used')
        yield
async def test_real_sdk_runner_with_scripted_model(repo,scope):
    a=Action(kind='create_case',application=Application(company='Demo Inc',role='Analyst'))
    agent=make_agent()
    model=ScriptedModel([
        ResponseFunctionToolCall(type='function_call',name='propose_action',call_id='call_1',arguments=json.dumps({'action':a.model_dump(mode='json')})),
        ResponseOutputMessage(id='msg_1',type='message',role='assistant',status='completed',content=[ResponseOutputText(type='output_text',text='Please approve the proposed case.',annotations=[])])
    ])
    ctx=Context(repo,Retriever(repo,None),scope,'request')
    result=await Runner.run(agent,'Create a case for Demo Inc Analyst',context=ctx,max_turns=3,run_config=RunConfig(model=model,tracing_disabled=True))
    assert result.final_output=='Please approve the proposed case.'
    assert repo.inventory(scope)==[]
    assert len(ctx.staged)==1
    assert repo.decision(scope,ctx.staged[0]['id'],True)['status']=='applied'
