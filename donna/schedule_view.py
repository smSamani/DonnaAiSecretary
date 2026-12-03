"""Authoritative, scope-local schedule view; reminders are points, never invented calendar blocks."""
from datetime import datetime,timedelta,time
from .repository import encoded
from .task_intents import zone_info

def read_schedule(repo,s,now,zone,days_from_now=0,period='all',include_history=True):
    tz=zone_info(zone)
    day=now.astimezone(tz).date()+timedelta(days=days_from_now)
    start=datetime.combine(day,time(0),tz);end=start+timedelta(days=1)
    if period=='morning':end=datetime.combine(day,time(12),tz)
    elif period=='afternoon':start=datetime.combine(day,time(12),tz);end=datetime.combine(day,time(18),tz)
    elif period=='evening':start=datetime.combine(day,time(18),tz)
    args=(*repo.scope(s),start,end)
    with repo.conn() as c:
        scheduled=c.execute("""SELECT task,due,status FROM reminders WHERE owner=%s AND chat=%s
            AND due>=%s AND due<%s ORDER BY due,id LIMIT 100""",args).fetchall()
        proposals=c.execute("""SELECT action->>'task' task,(action->>'due')::timestamptz due,status,
            expires_at FROM approvals WHERE owner=%s AND chat=%s AND action->>'kind'='create_reminder'
            AND (action->>'due')::timestamptz >=%s AND (action->>'due')::timestamptz<%s
            AND status!='applied' ORDER BY due,id LIMIT 100""",args).fetchall()
        drafts=c.execute("""SELECT task,local_date,local_time,zone,question FROM task_intents
            WHERE owner=%s AND chat=%s AND state='open' AND (local_date=%s OR local_date IS NULL)
            ORDER BY updated_at,id LIMIT 18""",(*repo.scope(s),day)).fetchall()
    active=[r for r in scheduled if r['status']=='pending'];history=[r for r in scheduled if r['status']!='pending']
    pending=[r for r in proposals if r['status']=='pending' and r['expires_at']>now]
    rejected=[r for r in proposals if r not in pending]
    return encoded({'date':day,'timezone':zone,'period':period,'confirmed':active,'awaiting_approval':pending,
        'unfinished':drafts,'history':history+rejected if include_history else [],
        'scope':'Donna reminders only; no calendar integration or durations. No scheduled reminder does not prove free time.'})

def format_schedule(data,language):
    fa=language=='fa';fing=language=='finglish';tz=zone_info(data['timezone'])
    title=(f"برنامهٔ {data['date']}:" if fa else f"Barname-ye {data['date']}:" if fing else f"Schedule for {data['date']}:")
    lines=[title]
    if data['confirmed']:
        lines.append('یادآوری‌های ثبت‌شده:' if fa else 'Reminder-haye sabt shode:' if fing else 'Confirmed reminders:')
        for r in data['confirmed']:
            lines.append(f"• {datetime.fromisoformat(r['due']).astimezone(tz):%H:%M} — {r['task']}")
    else:lines.append('هیچ یادآوری فعالی برای این بازه ثبت نشده.' if fa else 'Reminder-e faali vase in baze sabt nashode.' if fing else 'No confirmed reminders in this time range.')
    for key, label in [('awaiting_approval','در انتظار تأیید:' if fa else 'Awaiting approval:'),('unfinished','تسک‌های ناتمام (هنوز زمان قطعی ندارند):' if fa else 'Unfinished tasks (not scheduled):')]:
        if data[key]:
            lines.append(label)
            for r in data[key]:
                prefix=f"{datetime.fromisoformat(r['due']).astimezone(tz):%H:%M} — " if r.get('due') else ''
                lines.append('• '+prefix+r['task'])
    if data['history']:
        lines.append('سوابق لغوشده، ردشده یا تکمیل‌شده (جزو برنامهٔ فعال نیستند):' if fa else 'Past/cancelled/declined items (not active):')
        for r in data['history']:
            lines.append(f"• {datetime.fromisoformat(r['due']).astimezone(tz):%H:%M} — {r['task']}")
    lines.append('فقط یادآوری‌های دانا بررسی شده‌اند؛ مدت کارها و تقویم خارجی مشخص نیست.' if fa else 'Only Donna reminders are checked; durations and external calendar are unknown.')
    return '\n'.join(lines)
