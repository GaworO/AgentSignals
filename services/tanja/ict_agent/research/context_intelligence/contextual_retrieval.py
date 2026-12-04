"""Context-specific research retrieval v4; preserves the frozen v3 retriever.

No strategy is selected by this module. Each query has verified as-of parents.
BM25 ranks every library rule; source reviews never get a ranking bonus or
automatic fallback slot. Scope permissions are separate from lexical relevance.
This is a per-research-job index, never an HTTP-worker startup cache.
"""
import json
import math
import re
from collections import Counter
from decimal import Decimal
from ...common import digest

VERSION = 'ict-context-retrieval-v4.3'
TF_WORDS = {60:'one minute',300:'five minute',900:'fifteen minute',3600:'hourly',14400:'four hour',86400:'daily'}
STOP = set('a an the is are was were of to and or in at for with from that this it as be by on into its then than not'.split())

# Source-local review overlay only; NEVER used as a preferred retrieval list.
# Context permission does not transfer an execution model, multiplier or stop.
REVIEWS = {
 'kNlySn81dmo-003': ('GENERAL_CONCEPT',None,['SWEEP','FVG','DISPLACEMENT'],'BOTH',None,
   ['Selected directional draw','Related raid, opposing selected shift and displacement gap','Discretionary swing selection']),
 'kNlySn81dmo-009': ('GENERAL_CONCEPT',None,['PIVOT','PRIOR_RTH_LEVEL','FVG'],'BOTH',None,
   ['Source-appropriate dealing range and target priority','Prior RTH is not automatically the prior PM session specified in this source','No universal partial-taking rule']),
 'IEa1N0rTtbc-045': ('GENERAL_CONCEPT',None,['PIVOT'],'BOTH',None,
   ['Chosen directional context','Resting stops remain a hypothesis, not observed orders']),
 'C7CwjBOtHwM-005': ('GENERAL_CONCEPT',None,['PRIOR_RTH_LEVEL','PIVOT'],'BOTH',None,
   ['Exact named session/day/week reference','Target priority; nearest arbitrary pivot alone is insufficient']),
 'nv0ey5UyOmY-014': ('GENERAL_CONCEPT',None,['SWEEP','FVG','DISPLACEMENT'],'SHORT',None,
   ['Bearish bias','Selected raid and related short-term-low break','Entry gap in that displacement leg']),
 'nv0ey5UyOmY-010': ('GENERAL_CONCEPT',None,['SWEEP','DISPLACEMENT','FVG'],'LONG',None,
   ['Selected old low and displacement above it','Bounded absence is not proof of a failed setup']),
 'L-ReMHiavPM-005': ('INSTRUMENT_EXAMPLE',['NQ'],['SWEEP','FVG'],'SHORT',None,
   ['Break of the selected short-term low','A raid without the required breakdown/gap is not this entry','NQ example is not an MNQ execution certification']),
 'gGxVE8zUIRQ-010': ('INSTRUMENT_EXAMPLE',['ES'],['IFVG'],'LONG',300,
   ['Subsequent-candle retest','ES catch-up context','Stop/target/order mechanics and visual confirmation']),
 'gGxVE8zUIRQ-016': ('INSTRUMENT_EXAMPLE',['ES'],['IFVG'],'LONG',60,
   ['Separate minute refinement','New-candle return','Do not infer a five-minute close or transfer ES execution to NQ']),
 'gGxVE8zUIRQ-017': ('INSTRUMENT_EXAMPLE',['ES'],['FVG'],'LONG',None,
   ['Advanced discretionary alternative','Dow data missing','All-index alignment is not NQ/MNQ agreement']),
 '043OW8trIJE-021': ('OTHER_INSTRUMENT_EXAMPLE',['DXY'],['CANDLE'],'LONG',None,
   ['Selected down-close block','Visual verification','DXY candle-selection example is not an ES/NQ execution rule']),
 '043OW8trIJE-022': ('OTHER_INSTRUMENT_EXAMPLE',['DXY'],['CANDLE'],'LONG',None,
   ['Selected lower opening in illustrated DXY discount delivery','Retest response and visual verification','No universal lowest-open detector']),
 'tRq1hyGGtl4-011': ('INSTRUMENT_EXAMPLE',['ES'],['FVG'],'SHORT',None,
   ['Bearish draw and equal lows','Sufficient framework and selected gap return','Stop absent; entry window is not liquidation deadline']),
 'tRq1hyGGtl4-009': ('SOURCE_WINDOW_CONTEXT',None,['FVG'],'BOTH',None,
   ['London example is not the New York AM window','Holding duration differs from entry window']),
 'IEa1N0rTtbc-036': ('INSTRUMENT_EXAMPLE',['ES'],['PIVOT'],'LONG',None,
   ['Recent energetic low-to-higher-high swing beyond equal highs','Engineering latest-pivot range is not necessarily this source range','Visual/timeframe ambiguity']),
 'G8-z91acgG4-014': ('GENERAL_CONCEPT',None,['SWEEP'],'BOTH',None,
   ['Context of old extreme','Turtle Soup name supplies no complete mechanical trigger, stop or target']),
}
# Exact passages were read, with example-local limitations retained. Unknown
# instrument identity is not converted to universal execution applicability.
REVIEWS.update({
 'gGxVE8zUIRQ-032':('INSTRUMENT_EXAMPLE',['ES'],['FVG'],'LONG',60,['Intact ES range and two breaker reactions','Rise above resisting five-minute gap and highs; then minute return/rebalance','Expected delivery and source-specific buy-side objective not established']),
 'tmeCWULSTHc-014':('GENERAL_CONCEPT',None,['SWEEP','FVG'],'SHORT',None,['Chosen bearish weekly/contextual draw','Post-raid selected short-term-low break','Return into related imbalance; raid alone is not entry','Chart boundaries require visual verification']),
 'nv0ey5UyOmY-016':('GENERAL_CONCEPT',None,['FVG'],'BOTH',None,['Selected OLD FVG location and directional bias','Subsequent related shift and NEW entry gap','Long reversal of diagram expressly permitted; partial old-gap fill sufficient']),
 '7rbV8aWkcqY-004':('OTHER_INSTRUMENT_EXAMPLE',['EURJPY'],['SWEEP','FVG'],'LONG',None,['Forex example; no automatic index transfer','Selected gap needs chart']),
 'eai0nHhAC8w-018':('OTHER_INSTRUMENT_EXAMPLE',['FOREX_EXAMPLE'],['FVG'],'SHORT',900,['Forex-specific NY session; no index execution transfer']),
 'gGxVE8zUIRQ-005':('INSTRUMENT_EXAMPLE',['ES'],['IFVG'],'LONG',300,['ES laggard catch-up context','Subsequent return after reclaim','Do not transfer to leading NQ']),
 'gGxVE8zUIRQ-033':('SOURCE_WINDOW_CONTEXT',None,['FVG'],'LONG',None,['Morning window alone is not a setup','Intact range, bullish narrative and selected FVG/rebalance']),
 'pwO-E-OOH5k-009':('TIMEFRAME_EXAMPLE',None,['PIVOT'],'BOTH',2592000,['Monthly chart absent','Cannot certify latest intraday pivot pair from monthly example']),
 'vuBRMFhFZAY-010':('SESSION_EXAMPLE',None,['SWEEP','FVG'],'BOTH',None,['New York lunch extrema and PM delivery','Fifteen-second demonstration differs from minute baseline']),
 'HFWqQelvrJw-006':('SESSION_EXAMPLE',None,['IFVG'],'SHORT',60,['MOC context approaching the close','Volume imbalance boundary and shallow retest','Instrument not verified for execution']),
 'EpGQnhjXBq8-027':('SESSION_EXAMPLE',None,['FVG'],'SHORT',60,['PM buy-side objective fulfilled','Related shift, distinct first-return vs confirmation-return variants']),
 '36184dDAqtM-015':('SESSION_EXAMPLE',None,['FVG','SWEEP'],'LONG',None,['Afternoon narrative from daily and intraday gaps','Specific discount leg and chosen sell-stop run; narrative alone insufficient']),
 'S9ORTYmXwdE-003':('CONTRAST_CONCEPT',None,['CANDLE'],'BOTH',None,['Illustrated downside HTF draw with upward rebalance','Window returns alone do not establish that draw or its inverse']),
 'cRbPS3uxkj4-014':('CONTRAST_CONCEPT',None,['CANDLE'],'BOTH',None,['Study alternative interpretations; does not identify a valid flag in this packet']),
 'WDattjFvNBc-004':('OTHER_INSTRUMENT_EXAMPLE',['JPY_EXAMPLE'],['SWEEP'],'SHORT',None,['Japanese-yen daily premium/London illustration; no automatic index transfer']),
 'IEz14O23h9w-035':('OBSERVATION_CONCEPT',None,['IFVG'],'LONG',None,['Purge/open reclaim and selected enclosing buy model','Adjacent volume imbalance changes boundary','Example instrument/TF execution scope unverified']),
 'O217xQsEUgI-003':('OBSERVATION_CONCEPT',None,['IFVG'],'LONG',None,['Already identified gap and existing long','Immediate response after deep retest','Stop adjustment is not initial universal stop; contract tick unverified']),
 'QKc_i90chVg-015':('OBSERVATION_CONCEPT',None,['FVG'],'SHORT',60,['Related displacement, equal lows and bearish block','Retrospectively narrated market entry is not a replay fill rule','Instrument execution scope unverified']),
})
WINDOWS={'tRq1hyGGtl4-011':(600,660),'tRq1hyGGtl4-009':(180,240),'gGxVE8zUIRQ-033':(600,660),
 'vuBRMFhFZAY-010':(810,960),'EpGQnhjXBq8-027':(810,960),'36184dDAqtM-015':(720,960),'HFWqQelvrJw-006':(940,960)}
# Broad PM/MOC intervals are engineering relevance filters, not newly inferred
# entry windows. Exact original source wording remains in each requirement.



def words(text):
    text = text.casefold().replace('bullish','long').replace('bearish','short')
    text = re.sub(r'\bfvg\b','fair value gap',text)
    text = re.sub(r'\bifvg\b','inversion fair value gap',text)
    return [w for w in re.findall(r'[a-z0-9]+',text) if w not in STOP]


def scope(rule, symbol, direction, facts, contract=None, minute=None):
    """Meaningful source permission, independent of missing contract specs."""
    row = REVIEWS.get(rule['id'].removeprefix('full-assistant-'))
    if not row:
        return {'status':'SOURCE_SCOPE_UNREVIEWED','context_allowed':False,'execution_allowed':False,
                'observation_ids':[],'missing':['Independent source-local semantic/instrument review'],
                'rule_direction':rule.get('direction','UNKNOWN')}
    kind, symbols, kinds, branch, tf, missing = row
    state = ('OTHER_INSTRUMENT_EXAMPLE' if symbols and symbol not in symbols else
             'OPPOSING_SOURCE_BRANCH' if branch not in ('BOTH',direction) else 'CONTEXT_MATCH_AVAILABLE')
    matching = [i for i,o in facts.items() if o['contract']['instrument']==symbol and o['kind'] in kinds
                and (contract is None or o['contract']['identifier']==contract)
                and (tf is None or o['timeframe_seconds']==tf)
                and (branch=='BOTH' or o['attributes'].get('direction') in (None,branch))]
    if state=='CONTEXT_MATCH_AVAILABLE' and not matching: state='NOT_OBSERVED_IN_BOUNDED_PACKET'
    window=WINDOWS.get(rule['id'].removeprefix('full-assistant-'))
    if state=='CONTEXT_MATCH_AVAILABLE' and window and (minute is None or not window[0]<=minute<window[1]):
        state=('OUTSIDE_SOURCE_ENTRY_WINDOW' if rule['id'].removeprefix('full-assistant-') in ('tRq1hyGGtl4-011','tRq1hyGGtl4-009','gGxVE8zUIRQ-033') else 'OUTSIDE_ENGINEERING_CONTEXT_WINDOW') if minute is not None else 'SOURCE_WINDOW_UNVERIFIED'
    return {'status':state,'context_allowed':state=='CONTEXT_MATCH_AVAILABLE','execution_allowed':False,
            'review_class':kind,'source_example_symbols':symbols,'rule_direction':branch,'source_timeframe_seconds':tf,
            'observation_ids':matching,'missing':missing,
            'identity_note':'Archive root supports scoped observation; unverified expiry/rollover blocks execution separately.',
            'absence_is_not_market_failure':True}


def queries(context):
    """Market features create information needs, not claims of source applicability."""
    out=[]; facts=context['facts']; now=context['as_of']
    for ins in context['instruments']:
        symbol, contract = ins['symbol'],ins['contract']
        def add(purpose,text,ids,weight=1.,direction=None,tf=None):
            ids=list(dict.fromkeys(ids))
            if any(i not in facts or facts[i]['availability_timestamp']>now or
                   (facts[i]['contract']['instrument'],facts[i]['contract']['identifier'])!=(symbol,contract) for i in ids):
                raise ValueError('QUERY_HAS_UNVERIFIED_OR_CROSS_SCOPE_PARENTS')
            item={'symbol':symbol,'contract':contract,'purpose':purpose,'text':text,'evidence_ids':ids,
                  'weight':round(weight,6),'direction':direction,'tf_seconds':tf,
                  'basis':'VERIFIED_AS_OF_OBSERVATION; information request, not setup qualification'}
            item['id']=digest(item)[:20];out.append(item)
        observed=[t for t in ins['timeframes'] if t['status']=='OBSERVED']
        higher=[t for t in observed if t['tf'] in ('D1','H4','H1')]
        lower=[t for t in observed if t['tf'] in ('M15','M5','M1')]
        ups=[t for t in higher if Decimal(t['window_change_points'])>0]
        downs=[t for t in lower if Decimal(t['window_change_points'])<0]
        text=('higher timeframe upward move lower timeframe retracement conflicting directional context' if ups and downs else
              'higher lower timeframe downward move continuation opposing liquidity draw' if higher and all(Decimal(t['window_change_points'])<0 for t in higher) else
              'higher timeframe upward move continuation opposing liquidity draw' if higher and all(Decimal(t['window_change_points'])>0 for t in higher) else
              'mixed flat or unavailable higher timeframe direction competing liquidity context')
        add('MULTITIMEFRAME_CONTEXT',text,[t[k]['evidence_id'] for t in observed for k in ('first','last')],.6)
        for r in ins['candidate_ranges'][:1]:
            add('RANGE_SELECTION',f"{r['location'].lower()} dealing range selection recent energetic swing equilibrium premium discount anchors",
                [r['low']['evidence_id'],r['high']['evidence_id'],ins['current']['evidence_id']],.8,tf=next((n for n,label in {60:'M1',300:'M5',900:'M15',3600:'H1',14400:'H4',86400:'D1'}.items() if label==r['tf']),None))
        levels=ins['liquidity_hypotheses']
        if levels:
            add('TARGET_COMPARISON','opposing liquidity profit targets nearest beyond equilibrium old highs lows previous session daily extremes competing objectives',
                [x['anchor']['evidence_id'] for x in levels],1.2)
        else:
            add('TARGET_UNAVAILABLE','directional draw missing target wait no trade old highs lows liquidity objective',
                [ins['current']['evidence_id']] if ins['current'] else [],1.2)
        events=[facts[i] for i in ins['recent_events']]
        for kind in ('SWEEP','FVG','IFVG','DISPLACEMENT'):
            # Keep the latest observation for each direction/TF, then the two
            # freshest distinct variants. No rotating lists or case-ID bonuses.
            unique={}
            for event in sorted(events,key=lambda e:e['availability_timestamp']):
                if event['kind']==kind: unique[(event['attributes'].get('direction'),event['timeframe_seconds'])]=event
            for e in sorted(unique.values(),key=lambda e:(-e['availability_timestamp'],e['evidence_id']))[:2]:
                direction=e['attributes'].get('direction'); side='bullish' if direction=='LONG' else 'bearish'
                tf=e['timeframe_seconds']; age=now-e['availability_timestamp'];weight=1/(1+age/1800)
                if kind=='SWEEP': q=('sell side old low raid alone wait displacement market structure shift fair value gap' if direction=='LONG' else 'buy side old high raid alone wait short term low break market structure shift fair value gap')
                elif kind=='IFVG': q=f"{TF_WORDS.get(tf,'intraday')} {side} inversion fair value gap close {'above' if direction=='LONG' else 'below'} next candle retest invalidation"
                elif kind=='FVG':q=f"{TF_WORDS.get(tf,'intraday')} {side} fair value gap displacement retracement entry context"
                else:q=f"{TF_WORDS.get(tf,'intraday')} {side} displacement opposing structure shift confirmation"
                add(kind,q,[e['evidence_id']],weight,direction,tf)
        gaps=[e['evidence_id'] for e in events if e['kind']=='FVG']
        minute=context['session']['minute_of_day']
        if gaps:
            q='New York morning ten eleven Silver Bullet fair value gap entry time window'
            add('SESSION_ENTRY_SCOPE',q,gaps,.65)
    return out


class ContextRetriever:
    def __init__(self, library):
        self.library=library; self.catalogue=library.catalogue()
        with library.read() as db:self.rules={i:json.loads(p) for i,p in db.execute('SELECT id,payload FROM rules')}
        self.members={i:[f['id'] for f in self.catalogue if i in f['supporting_rule_ids']] for i in self.rules}
        self.docs={i:Counter(words(' '.join([r['model'],r['description'],*r.get('concepts',[]),*map(str,r['fields'].values())]))) for i,r in self.rules.items()}
        lengths=[sum(d.values()) for d in self.docs.values()];self.average=sum(lengths)/len(lengths)
        df=Counter(t for d in self.docs.values() for t in d)
        self.idf={t:math.log(1+(len(self.docs)-v+.5)/(v+.5)) for t,v in df.items()}

    def _family_facet(self, rule_id, query):
        # Retrieval routing only, never a strategy selector. An IFVG question
        # cannot be answered by an ordinary FVG rule merely sharing three words.
        r=self.rules[rule_id];labels=(r['model']+' '+r['description']+' '+' '.join(r.get('concepts',[]))).lower()
        if query['purpose']=='IFVG':return 'ifvg' in labels or 'inversion' in labels or 'inverted' in labels
        if query['purpose']=='SESSION_ENTRY_SCOPE':return 'silver_bullet' in self.members[rule_id] or 'silver bullet' in labels
        return True

    def _score(self, rule_id, query):
        d=self.docs[rule_id];length=sum(d.values()); score=0.
        matched=[]
        for t in sorted(set(words(query['text'])) & set(d)):
            score+=self.idf[t]*d[t]*2.2/(d[t]+1.2*(.25+.75*length/self.average));matched.append(t)
        direction=self.rules[rule_id]['direction']
        # Opposite branches remain discoverable as contrast, never are labelled
        # market failures. This factor changes ranking, not qualification.
        factor=.45 if query['direction'] and direction in ('LONG','SHORT') and direction!=query['direction'] else 1.
        return score*factor, matched, factor

    def retrieve(self, context, *, additional_queries=()):
        qs = queries(context) + list(additional_queries)
        facts = context['facts']
        for query in additional_queries:
            if not query['evidence_ids'] or any(
                facts[key]['availability_timestamp'] > context['as_of'] or
                (facts[key]['contract']['instrument'], facts[key]['contract']['identifier']) !=
                (query['symbol'], query['contract']) for key in query['evidence_ids']
            ):
                raise ValueError('QUERY_HAS_UNVERIFIED_OR_CROSS_SCOPE_PARENTS')
        trace=[]; by_symbol={}; need_choices={}
        for q in qs:
            ranking=sorted(((i,*self._score(i,q)) for i in self.rules if self._family_facet(i,q)),key=lambda x:(-x[1],x[0]))
            top=ranking[:30]; max_score=top[0][1] or 1
            # A question must retain its highest ranked eligible answer. Summing
            # all needs alone otherwise buries specific targets/retests under
            # generic terms. This is question coverage, never source diversity.
            eligible=[]
            for ident,score,terms,factor in top:
                review=REVIEWS.get(ident.removeprefix('full-assistant-'))
                mismatch=bool(review and ((review[1] and q['symbol'] not in review[1]) or
                    (q['direction'] and review[3] not in ('BOTH',q['direction'])) or
                    (q['tf_seconds'] and review[4] and q['tf_seconds']!=review[4])))
                window=WINDOWS.get(ident.removeprefix('full-assistant-'))
                if window and q['purpose']!='SESSION_ENTRY_SCOPE' and not window[0]<=context['session']['minute_of_day']<window[1]: mismatch=True
                if not mismatch: eligible.append(ident)
            chosen=eligible[0] if eligible else None
            if chosen: need_choices.setdefault(q['symbol'],[]).append((q['id'],chosen))
            trace.append({'query':q,'family_facet': 'IFVG_OR_INVERSION_EXPLICIT' if q['purpose']=='IFVG' else 'SILVER_BULLET' if q['purpose']=='SESSION_ENTRY_SCOPE' else 'ALL_FAMILIES','candidate_rule_count':len(ranking),'question_winner':chosen,'known_scope_mismatches_excluded_from_question_winner': [x[0] for x in top if x[0] not in eligible],'top_matches':[{'rule_id':i,'source_ids':sorted({r['video_id'] for r in self.rules[i]['references']}),
                'bm25_score':round(score,8),'matched_terms':terms,'direction_factor':factor} for i,score,terms,factor in top]})
            scores=by_symbol.setdefault(q['symbol'],{})
            for i,score,_,_ in top:
                # Bounded evidence-need coverage, not family diversity. A rule
                # must earn its rank from the actual query it answers.
                entry=scores.setdefault(i,{'score':0.,'queries':[]})
                entry['score']+=q['weight']*score/max_score
                entry['queries'].append({'query_id':q['id'],'purpose':q['purpose'],'weighted_score':round(q['weight']*score/max_score,8)})
        selected=[]; selections=[]
        for symbol,scores in sorted(by_symbol.items()):
            ranked=sorted(scores,key=lambda i:(-scores[i]['score'],i))
            chosen=list(dict.fromkeys(i for _,i in need_choices[symbol]))
            selections.append({'symbol':symbol,'ranked_rules':[{'rule_id':i,'score':round(scores[i]['score'],8),'query_contributions':scores[i]['queries']} for i in ranked[:30]],'selected':chosen,'question_coverage':need_choices[symbol]})
            for i in chosen:
                if i not in selected:selected.append(i)
        # One earned winner per actual question; duplicated rules are retained once.
        # No preferred source, family quota, outcome label or rotating list.
        details=[]; matrix=[]
        for i in selected:
            item=self.library.rule(i);rule=item['rule']
            if any(digest(p['cues'])!=p['reference']['passage_sha256'] for p in item['passages']):raise ValueError('SOURCE_PASSAGE_INTEGRITY')
            details.append({'id':i,'rule_sha256':digest(rule),'family_ids':self.members[i],
                'rule':rule,'passages':item['passages'],'sources':[{'video_id':p['reference']['video_id'],'start':p['reference']['start'],'url':p['reference']['url'],'passage_sha256':p['reference']['passage_sha256']} for p in item['passages']],
                'scopes':{f'{s}:{d}':scope(rule,s,d,context['facts'],next(x['contract'] for x in context['instruments'] if x['symbol']==s),context['session']['minute_of_day']) for s in by_symbol for d in ('LONG','SHORT')},
                'score_by_symbol':{s:round(sc.get(i,{}).get('score',0),8) for s,sc in by_symbol.items()},
                'selection_is_not_applicability':True})
            for ins in context['instruments']:
                for d in ('LONG','SHORT'):
                    matrix.append({'rule_id':i,'symbol':ins['symbol'],'contract':ins['contract'],'direction':d,
                        **scope(rule,ins['symbol'],d,context['facts'],ins['contract'],context['session']['minute_of_day']),
                        'market_data': 'PARTIAL_RECENT_GRID' if ins['missing_rth_m1_closes_last_hour'] else 'RECENT_RTH_GRID_PRESENT',
                        'contract_execution':'BLOCKED_UNVERIFIED_EXPIRY_ROLLOVER' if ins['contract_status']!='VERIFIED' else 'SPEC_VERIFIED'})
        ranked_families=[]
        for f in self.catalogue:
            scores={s:max((sc.get(i,{}).get('score',0) for i in f['supporting_rule_ids']),default=0) for s,sc in by_symbol.items()}
            ranked_families.append({'id':f['id'],'name':f['name'],'kind':f['kind'],'scores':scores,
                'detailed_rules':[i for i in selected if i in f['supporting_rule_ids']],
                'state':'LEXICAL_RELEVANCE_REQUIRES_SOURCE_AND_MARKET_INTERPRETATION' if max(scores.values(),default=0)>0 else 'NOT_ASSESSED',
                'not_retrieved_is_not_excluded':True})
        return {'version':VERSION,'library_release':self.library.summary()['release_id'],'queries':qs,'query_trace':trace,
                'selections':selections,'rules':details,'families':sorted(ranked_families,key=lambda f:(-max(f['scores'].values()),f['id'])),
                'applicability_matrix':matrix,'source_scope_review_sha256':digest(REVIEWS),
                'ranking':f'BM25 over {len(self.rules)} source rules with explicit IFVG/Silver Bullet question facets; model/description/concepts/conditions; question winners with scope exclusions; weighted per-instrument scores retained for audit',
                'execution_authorized':False}


def old_trace(retriever,context):
    """Explain the old deterministic output, including forced reviewed slots."""
    from .retrieval import tokens
    old=retriever.retrieve(context);terms=tokens(' '.join(old['queries']))
    scores={i:sum(retriever.idf.get(w,0) for w in t & terms) for i,t in retriever.words.items()}
    return {'queries':old['queries'],'query_terms':sorted(terms),
        'fact_kind_signature':sorted({o['kind'] for o in context['facts'].values()}),
        'selected':[{'rule_id':r['id'],'source_ids':sorted({p['video_id'] for p in r['references']}),'score':scores[r['id']],
            'family_ids':r['family_ids'],'reviewed_preferred_slot':r['id'] in retriever.reviews,
            'matched_terms':sorted(retriever.words[r['id']] & terms)} for r in old['rules']],
        'family_ranking':old['catalogue'],'model_application_bug':'offline_fixture breaks after first suitable hypothesis in ES-first instrument ordering',
        'ranking_ignores':['instrument','direction','timeframe-specific events','recency','range position','session clock','target alternatives'],
        'indexing':'All 2442 rules indexed; only model/description/concepts scored. Fulltext hits do not affect detailed-rule rank.',
        'fallback':'Reviewed rules are inserted ahead of each top-family lexical candidate, then truncated at twelve.'}
