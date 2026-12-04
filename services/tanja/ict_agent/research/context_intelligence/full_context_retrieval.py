"""Version E retrieval queries and lossless presentation for offline decisions."""
from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo

from ...common import digest
from .full_context import RETRIEVAL_NEEDS, check_market

TF={'MN':2592000,'W1':604800,'D1':86400,'H4':14400,'H1':3600,'M15':900,'M5':300,'M1':60}


def safe_cues(text, cutoff):
    day = datetime.fromtimestamp(cutoff, ZoneInfo('America/New_York'))
    dates = (day.date().isoformat(), day.strftime('%B %d, %Y'),
             f'{day:%B} {day.day}, {day:%Y}', day.strftime('%m/%d/%Y'))
    return all(value.casefold() not in text.casefold() for value in dates)


def note(bs):
    if not bs:return 'history unavailable'
    d='upward' if bs[-1][4]>bs[0][4] else 'downward' if bs[-1][4]<bs[0][4] else 'flat'
    top=max(a[2] for a in bs);bot=min(a[3] for a in bs);mid=(top+bot)/2;px=bs[-1][4]
    loc='premium' if px>mid else 'discount' if px<mid else 'equilibrium'
    return f'{d} observed close change {loc} within observed window'
def contextual_questions(context, market, purpose):
    c = deepcopy(context)
    if len(c['instruments']) != 1:
        raise ValueError('FULL_CONTEXT_REQUIRES_ONE_FOCUSED_CONTRACT')
    i=c['instruments'][0]
    if not i['current']:
        raise ValueError('FULL_CONTEXT_CURRENT_MARK_REQUIRED')
    parent=c['facts'][i['current']['evidence_id']]
    anchor={}
    for tf,bs in market['ohlc'].items():
        ids=[]
        for j in sorted({0,len(bs)-1}) if bs else []:
            b=bs[j];ident=market['series_ids'][tf][j]
            c['facts'][ident]={**parent,'evidence_id':ident,'timeframe_seconds':TF[tf],
                               'market_timestamp':b[0],'availability_timestamp':b[5],
                               'prices':{k:str(v) for k,v in zip(('open','high','low','close'),b[1:5])}}
            if b[5] > c['as_of']:
                raise ValueError('FUTURE_QUERY_CANDLE')
            ids.append(ident)
        anchor[tf]=ids
    truth={tf:note(bs) for tf,bs in market['ohlc'].items()}
    contexts=[
      ('TP_MONTH_WEEK','monthly weekly narrative major higher timeframe draw competing weekly directional bias low resistance high resistance liquidity',('MN','W1','D1')),
      ('TP_D1_DOL','daily draw on liquidity previous weekly daily extremes old highs lows unconsumed sell side buy side opposing arrays',('W1','D1','H4')),
      ('TP_INTRADAY_RANGES','four hour hourly nested dealing range equilibrium premium discount internal external price objectives first target session drift',('H4','H1','M15')),
      ('TP_COMPETING_ARRAYS','opposing displacement fair value gap inversion market structure shift local execution against higher timeframe narrative',('H1','M15','M5','M1')),
      ('TP_SESSION_HORIZON','realistically attainable intraday session objective versus higher timeframe draw intermediate and primary liquidity target opposing PD arrays',('D1','H1','M5')),
      ('TP_FX_WEEKLY_STUDY','weekly target selection parent subordinate price swings body extremes projection confluence conservative profit objective FX',('W1','D1')),
      ('TP_CONSOLIDATION_STUDY','short term low resistance liquidity consolidations nested dealing range quadrant first objective four hour hourly PD arrays premium discount',('D1','H4','H1')),
      ('TP_TREND_STUDY','short term low resistance liquidity trending conditions weekly horizon opposing premium discount array four hour time remaining',('W1','D1','H4'))]
    qs=[]
    for query_purpose,text,tfs in contexts:
        refs=[a for f in tfs for a in anchor[f]] or [i['current']['evidence_id']]
        text+=' '+' '.join(k+' '+truth[k] for k in tfs)
        q=dict(symbol=i['symbol'],contract=i['contract'],purpose=query_purpose,text=text,evidence_ids=refs,
               weight=1.,direction=None,tf_seconds=None,basis='EXPANDED_CLOSED_PREFIX; observations are not inferred ICT bias')
        q['id']=digest(q)[:20]
        qs.append(q)
    if purpose != 'TP':
        parents = list(dict.fromkeys(ref for q in qs for ref in q['evidence_ids']))
        q = dict(symbol=i['symbol'], contract=i['contract'], purpose='OFFLINE_'+purpose,
                 text=RETRIEVAL_NEEDS[purpose]+' '+qs[0]['text'], evidence_ids=parents,
                 weight=1., direction=None, tf_seconds=None,
                 basis='ADDITIONAL_INFO_NEED_ONLY; NO_CHANGE_TO_EXISTING_ENTRY_OR_EXIT_RULES')
        q['id'] = digest(q)[:20]
        qs.append(q)
    return c,qs

def pick(ret, context, market, purpose):
    if purpose not in RETRIEVAL_NEEDS:
        raise ValueError('UNKNOWN_DECISION_PURPOSE')
    lib = ret.library
    check_market(market, context['as_of'], context['instruments'][0]['contract'])
    c,qs = contextual_questions(context, market, purpose)
    out = ret.retrieve(c, additional_queries=qs)
    for goal in out['queries']:
        if any(c['facts'][f]['availability_timestamp'] > c['as_of'] for f in goal['evidence_ids']):
            raise ValueError('FUTURE_QUERY_EVIDENCE')
    # Shared 2,515-rule ranking plus a separately reported, required coverage
    # of each newly recovered lecture. The best passage for its query can vary.
    out['recovered_supplement']=[]
    kinds={'nNEt9QTCTtk':'TP_FX_WEEKLY_STUDY','y0lVKWLsZeM':'TP_CONSOLIDATION_STUDY','O69iFqP1j7o':'TP_TREND_STUDY'}
    items={v['id']:v for v in out['rules']}
    for vid, query_purpose in kinds.items():
        opt = lib.by_video[vid]
        q=next(q for q in qs if q['purpose']==query_purpose)
        ranked=sorted([(i,*ret._score(i,q)) for i in opt],key=lambda v:(-v[1],v[0]))
        i,score,terms,_=ranked[0]
        if score<=0:continue
        out['recovered_supplement'].append(dict(id=i,source=vid,score=score,matched=terms,query_id=q['id'],selection='REQUIRED_RECOVERED_SOURCE_COVERAGE; chosen passage via current BM25 need'))
        if i not in items:
            items[i]=dict(id=i,passages=lib.rule(i)['passages'],rule=lib.rule(i)['rule'],family_ids=[],scopes={})
    cleaned=[]
    for i,val in items.items():
        rr=val['rule']
        passages=[]
        for pack in val['passages']:
            ref=pack['reference'];full=' '.join(k['text'] for k in pack['cues'])
            if digest(pack['cues']) != ref['passage_sha256']:
                raise ValueError('SOURCE_PASSAGE_INTEGRITY')
            passages.append(dict(video=ref['video_id'],start=ref['start'],end=ref['end'],sha256=ref['passage_sha256'],text=full))
        if not safe_cues(rr['description']+' '.join(p['text'] for p in passages), market['cutoff']):
            out.setdefault('date_guard_exclusions',[]).append(i);continue
        cleaned.append(dict(id=i,description=rr['description'],fields=rr['fields'],
            review_status=rr['status'],candidate_only=i in lib.candidate,
            scopes=val['scopes'] if i not in lib.recovered else {'status':'FX_WEEKLY_CONCEPT_ONLY','execution_allowed':False,'visual_confirmation':'ABSENT'},
            passages=passages))
    families=sorted({f for v in out['rules'] for f in v['family_ids']})
    programs=[dict(id=p['id'],family=p['family'],readiness=p['readiness']) for f in families for p in lib.programs(f)]
    out['searched_rules']=len(ret.rules)
    out['delivered_ids']=[rr['id'] for rr in cleaned]
    return cleaned,programs,out
