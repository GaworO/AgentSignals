"""Version E neutral lookback over the existing Market State Engine.

Input sessions have passed the caller's archive admission. No archive access,
execution logic or file writes occur here.
"""
import collections
import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np

from ...market import advance, completed_week, context, fresh_state

NY=ZoneInfo('America/New_York')
NEED={'MN':12,'W1':26,'D1':60,'H4':120,'H1':240,'M15':192,'M5':288,'M1':720}
NAMES={1:'M1',5:'M5',15:'M15',60:'H1',240:'H4',1440:'D1'}
def stamp(d,m):
    return int((dt.datetime.fromisoformat(d).replace(tzinfo=NY)+dt.timedelta(minutes=m)).timestamp())
def local(t):return dt.datetime.fromtimestamp(t,NY).isoformat(timespec='minutes')
def date(t):return dt.datetime.fromtimestamp(t,NY).date()
def bar(row):return [row[k] for k in ('ts','open','high','low','close','end')]
def period(id_,items):
    return dict(id=id_,symbol='MNQ',contract=items[0]['contract'],
        ts=items[0]['ts'],end=items[-1]['end'],available_at=items[-1]['available_at'],
        open=items[0]['open'],high=max(x['high'] for x in items),
        low=min(x['low'] for x in items),close=items[-1]['close'])
def week_month(daily,cut):
    weeks={};months={}
    for b in daily:
        d=date(b['end']);monday=d-dt.timedelta(days=d.weekday())
        weeks.setdefault(monday,[]).append(b)
        months.setdefault(d.replace(day=1),[]).append(b)
    wk=[]
    for monday,bars in weeks.items():
        w=completed_week(bars)
        if w and len(bars)==5 and w['available_at']<=cut:
            wk.append(period(f"W1:{bars[0]['contract']}:{monday}",bars))
    mn=[]
    for first,bars in months.items():
        next_month=(first.replace(day=28)+dt.timedelta(days=4)).replace(day=1)
        if date(cut)<next_month:continue
        dates=[first+dt.timedelta(days=i) for i in range((next_month-first).days)]
        weekday_grid=[d for d in dates if d.weekday()<5]
        if [date(b['end']) for b in bars]!=weekday_grid:continue
        mn.append(period(f"MN:{bars[0]['contract']}:{first}",bars))
    return wk,mn

def objects(frames,events,ts,prices,cut):
    high,low,close=prices[:,1],prices[:,2],prices[:,3]
    rows=[]
    def select(id_,tf,kind,side,lo,hi,formed,known,refs):
        if known>cut:return
        i=int(np.searchsorted(ts,known))
        touch=np.flatnonzero((high[i:]>=lo)&(low[i:]<=hi))
        through=np.flatnonzero(high[i:]>hi if side in ('HIGH','SHORT') else low[i:]<lo)
        cross=np.flatnonzero(close[i:]>hi if side in ('HIGH','SHORT') else close[i:]<lo)
        at=lambda a:int(ts[i+int(a[0])]+60) if a.size else None
        rows.append([id_,tf,kind,side,lo,hi,formed,known,at(touch),at(through),at(cross),len(touch),refs])
    for event in events:
        kind=event['kind'];tf=NAMES.get(event['timeframe'],{390:'RTH',10080:'W1'}.get(event['timeframe']))
        if kind in {'PIVOT','EQUAL_EXTREMES','FVG','IFVG','PRIOR_SESSION_LEVEL','PRIOR_RTH_LEVEL','PRIOR_WEEK_LEVEL','SWEEP','STRUCTURE_BREAK'}:
            side=event.get('side',event.get('direction'))
            p=event.get('price')
            select(event['id'],tf,kind,side,event.get('lower',p),event.get('upper',p),
                   event.get('pivot_ts',event['ts']),event['available_at'],event['evidence_ids'])
    for tf in ('W1','MN'):
        # Higher-period extrema with full period IDs. No unverified OB/breaker labels.
        for b in frames[tf]:
            for side,col in [('HIGH','high'),('LOW','low')]:
                select(f"{b['id']}:{side}",tf,'COMPLETED_PERIOD_LEVEL',side,b[col],b[col],b['ts'],b['end'],[b['id']])
    # Daily/W1/monthly relationships are calendar-period geometry. The MSE's
    # contiguous physical-minute FVG predicate correctly excludes maintenance
    # breaks, so this neutral layer adds previous-completed-period geometry.
    for tf in ('D1','W1','MN'):
        records=frames[tf]
        def adjacent(a,b):
            x,y=date(a['end']),date(b['end'])
            if tf=='D1':
                n=x+dt.timedelta(days=1)
                while n.weekday()>4:n+=dt.timedelta(days=1)
                return n==y
            if tf=='W1':return y-x==dt.timedelta(days=7)
            return (y.year*12+y.month)-(x.year*12+x.month)==1
        piv={}; prior_piv={}; prior_zones=[]
        for i,b in enumerate(records):
            for z in prior_zones:
                lo,hi,direction,origin=z
                if lo is None:continue
                if (direction=='LONG' and b['close']<lo) or (direction=='SHORT' and b['close']>hi):
                    select(f"{origin}:IFVG:{b['ts']}",tf,'IFVG','SHORT' if direction=='LONG' else 'LONG',lo,hi,b['ts'],b['end'],[origin,b['id']])
                    z[0]=None
            if i<2:continue
            a,c=records[i-2:i]
            if not (adjacent(a,c) and adjacent(c,b)):continue
            refs=[a['id'],c['id'],b['id']]
            for side,key,sign in [('HIGH','high',1),('LOW','low',-1)]:
                px=c[key]
                if sign*px>max(sign*a[key],sign*b[key]):
                    origin=f"{c['id']}:PIVOT:{side}"
                    select(origin,tf,'PIVOT',side,px,px,c['ts'],b['end'],refs)
                    past=prior_piv.get(side)
                    if past and abs(past[0]-px)<=.25:
                        select(origin+':EQ',tf,'EQUAL_EXTREMES',side,px,px,c['ts'],b['end'],[past[1],origin])
                    prior_piv[side]=px,origin
            gap=(a['high'],b['low'],'LONG') if b['low']>a['high'] else (b['high'],a['low'],'SHORT') if b['high']<a['low'] else None
            if gap:
                lo,hi,direction=gap
                origin=f"{b['id']}:FVG:{direction}"
                select(origin,tf,'FVG',direction,lo,hi,a['ts'],b['end'],refs)
                prior_zones.append([lo,hi,direction,origin])
    return rows

def build_lookback(x, days, observed_meta, raw_ids):
    rec=x['record']; current=days[rec['date']]; contract=f"archive-id:{rec['iid']}"
    if current.iid != rec['iid'] or raw_ids[rec['date']] != {rec['iid']}:
        raise ValueError('LOOKBACK_CONTRACT_SCOPE')
    labels=[]
    boundary=None
    for d in sorted((k for k in raw_ids if k<rec['date']),reverse=True):
        if raw_ids[d]!={rec['iid']}:
            boundary={'last_older_observed_trade_date':d,'older_numeric_ids':sorted(raw_ids[d])}
            break
        if d in days:labels.append(d)
    prior=list(reversed(labels))
    state=fresh_state('MNQ',contract)
    cutoff=stamp(rec['date'],rec['cut'])
    frames=collections.defaultdict(list);events=[]
    # Feed all admitted minutes through existing Market State Engine. Retain emitted
    # closed frames outside its 80-bar live ring. No current/future minutes past cutoff.
    ts=[];price_grid=[]
    for d in prior+[rec['date']]:
        ses=days[d]
        if ses.iid != rec['iid']:
            raise ValueError('LOOKBACK_CONTRACT_SCOPE')
        stop=rec['cut']+360 if d==rec['date'] else len(ses.a)
        for t,values in zip(ses.utc_ns[:stop],ses.a[:stop],strict=True):
            t=int(t//1_000_000_000)
            op,hi,lo,cl=(values/4).tolist()
            fs,es=advance(state,dict(symbol='MNQ',contract=contract,source='FROZEN_MNQ_ARCHIVE',
                                  ts=t,received_at=t+60,open=op,high=hi,low=lo,close=cl))
            ts.append(t);price_grid.append((op,hi,lo,cl))
            for f in fs:
                if f['available_at'] > cutoff or f['end'] > cutoff:
                    raise ValueError('FUTURE_LOOKBACK_FRAME')
                frames[NAMES[f['timeframe']]].append(f)
            events.extend(es)
    frames['W1'],frames['MN']=week_month(frames['D1'],cutoff)
    full={k:len(frames[k]) for k in NEED}
    frames={k:frames[k][-v:] for k,v in NEED.items()}
    begins={k:(v[0]['ts'] if v else cutoff) for k,v in frames.items()}
    # Include events over the displayed window per TF and session-reference events
    # over the daily window. Keep broad original chronology for touch/traversal.
    admitted=[e for e in events if e['ts']>=begins[NAMES.get(e['timeframe'], 'D1')]]
    obj=objects(frames,admitted,np.array(ts,dtype=np.int64),np.array(price_grid),cutoff)
    z=context({'MNQ':state},cutoff)['MNQ']
    ranges=[]
    for tf,bs in frames.items():
        if not bs:continue
        for label,r in [('WINDOW',bs),('RECENT_LEG_REFERENCE',bs[-min(len(bs),20):])]:
            lo=min(r,key=lambda b:b['low']);hi=max(r,key=lambda b:b['high'])
            rg=dict(tf=tf,kind=label,low=lo['low'],high=hi['high'],eq=(lo['low']+hi['high'])/2,
                    anchors=[lo['id'],hi['id']],anchor_times=[local(lo['ts']),local(hi['ts'])],known_at=max(lo['end'],hi['end']))
            if rg not in ranges:ranges.append(rg)
    prop=collections.defaultdict(list)
    for o in obj:prop[o[1],o[2]].append(o)
    shortlist=[]
    # Navigation by object type, timeframe, recency and status, never a TP ranking.
    for (tf,kind),rows in sorted(prop.items()):
        lim=50 if tf in {'MN','W1','D1'} and kind in {'COMPLETED_PERIOD_LEVEL','PRIOR_SESSION_LEVEL'} else 3
        ordered=sorted(rows,key=lambda a:a[7])
        for o in [*ordered[-lim:],*[a for a in ordered if not a[9]][-2:]]:
            if o not in shortlist:shortlist.append(o)
    frame_summary={k:dict(requested=NEED[k],available=full[k],selected=len(v),missing=NEED[k]-len(v),
                          first_ts=v[0]['ts'] if v else None,last_end=v[-1]['end'] if v else None) for k,v in frames.items()}
    skip={d:s for d,s in observed_meta.items() if prior and prior[0]<=d<rec['date'] and s!='DATA_COMPLETE'}
    old_state={k:z[k] for k in ('previous_rth','previous_week','unavailable')}
    result=dict(id=x['id'],cutoff=cutoff,contract=contract,boundary=boundary,completed_days=prior,
        missing_same_id_sessions=skip,summary=frame_summary,ohlc={k:list(map(bar,v)) for k,v in frames.items()},
        series_ids={k:[a['id'] for a in v] for k,v in frames.items()},
        objects=obj,navigator=shortlist,ranges=ranges,mse_context=old_state,
        day_status='PARTIAL_CONTEXT' if any(r['missing']>0 for r in frame_summary.values()) else 'FULL_CONTEXT',
        limits='Archive bar-close availability. Missing/holiday-shortened dates omitted. W1 requires five verified same-ID sessions and MN the full observed weekday grid. No adjustment or contract stitching. Status only on admitted observations; hidden tails missing. Array touching, wick-through and closing-through are price geometry. No measured resting orders or source-certified OBs.')
    return result
