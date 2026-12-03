from datetime import datetime,timedelta,time
from zoneinfo import ZoneInfo
from uuid import uuid4
from donna.types import Action,Scope
from donna.schedule_view import read_schedule,format_schedule
from donna.agent import AgentRuntime
from donna.retrieval import Retriever
from ux_harness import Scripted,call,rt_settings
ZONE='Europe/Istanbul'
def reminder(repo,s,task,due,approve=True):
    p=repo.stage(s,str(uuid4()),Action(kind='create_reminder',task=task,due=due))
    if approve is not None:repo.decision(s,p['id'],approve)
    return p

async def test_schedule_query_is_read_only_and_separates_cancelled(repo,scope):
    now=datetime.now(ZoneInfo(ZONE)); day=now.date()+timedelta(days=1)
    def due(h):return datetime.combine(day,time(h),ZoneInfo(ZONE))
    reminder(repo,scope,'Call Alex',due(10),True)
    reminder(repo,scope,'Shopping',due(9),False)
    reminder(repo,scope,'Unapproved interview',due(11),None)
    reminder(repo,scope,'Afternoon work',due(15),True)
    reminder(repo,Scope(owner='foreign',chat=scope.chat),'Foreign task',due(10),True)
    plan=call('interpret_turn',{'plan':{'route':'schedule','schedule_days':1,'schedule_period':'morning','language':'fa'}})
    rt=AgentRuntime(repo,Retriever(repo,None),rt_settings(donna_timezone=ZONE),model=Scripted([plan],scripted_intake=True))
    result=await rt.reply_ex(scope,'q','فردا صبح چیکار دارم؟')
    assert 'Call Alex' in result.text and 'Shopping' in result.text and 'Unapproved interview' in result.text
    assert 'Foreign task' not in result.text and 'Afternoon work' not in result.text and not result.proposals
    data=read_schedule(repo,scope,now,ZONE,1,'morning')
    assert [r['task'] for r in data['confirmed']]==['Call Alex']
    assert [r['task'] for r in data['history']]==['Shopping']
    assert [r['task'] for r in data['awaiting_approval']]==['Unapproved interview']
    assert len(repo.reminders(scope))==2

async def test_scheduling_advises_nearby_confirmed_reminder_without_inventing_duration(repo,scope):
    now=datetime.now(ZoneInfo(ZONE));day=now.date()+timedelta(days=1);due=datetime.combine(day,time(10),ZoneInfo(ZONE))
    reminder(repo,scope,'Call Alex',due,True)
    message='Tomorrow at 10 call Sara'
    plan=call('interpret_turn',{'plan':{'route':'tasks','changes':[{'op':'new','task':'Call Sara','quote':message,'days_from_now':1,'clock':'10:00'}]}})
    rt=AgentRuntime(repo,Retriever(repo,None),rt_settings(donna_timezone=ZONE),model=Scripted([plan],scripted_intake=True))
    result=await rt.reply_ex(scope,'q',message)
    assert len(result.proposals)==1 and 'Call Alex' in result.text and '10:30' in result.text and 'Durations are unknown' in result.text
    assert len(repo.reminders(scope))==1
