"""Frozen Version E parity and native offline/Shadow request integration."""
from copy import deepcopy
from contextlib import contextmanager
import gzip
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

from services.tanja.ict_agent import reasoning
from services.tanja.ict_agent.research.context_intelligence.full_context import (
    LOOKBACK, RETRIEVAL_NEEDS, check_market, visible_receipt,
)
from services.tanja.ict_agent.research.context_intelligence.lookback import build_lookback
from services.tanja.ict_agent.research.library.repository import FullContextLibrary


@pytest.fixture(scope='module')
def frozen():
    root = os.environ.get('ICT_FULL_CONTEXT_FIXTURE_DIR')
    if not root:
        pytest.skip('The sealed market and licensed text fixtures are private assets')
    root = Path(root)
    with gzip.open(root / 'agentsignals-parity-fixture.json.gz', 'rt') as fixture:
        data = json.load(fixture)
    library = FullContextLibrary(root / 'knowledge-2515.sqlite', root / 'knowledge-supplement.json.gz')
    return library, data


def test_lookback_depth_is_version_e():
    assert tuple(LOOKBACK.values()) == (12, 26, 60, 120, 240, 192, 288, 720)
    assert sum(LOOKBACK.values()) == 1658


def test_frozen_knowledge_preserves_review_status(frozen):
    library, _ = frozen
    assert library.summary()['release_id'] == library.release_id
    with library.read() as db:
        assert db.execute('SELECT count(*) FROM rules').fetchone()[0] == 2515
    assert len(library.candidate) == 57
    assert len(library.recovered) == 16
    assert {library.rule(r)['rule']['status'] for r in library.candidate} == {'SOURCE_GROUNDED_CANDIDATE_NOT_IMPLEMENTED'}
    assert {library.rule(r)['rule']['status'] for r in library.recovered} == {'LOCAL_TRANSCRIPT_REVIEWED_TP_RESEARCH_ONLY'}


def test_archive_lookback_reproduces_e04(frozen):
    _, data = frozen
    original = os.environ.get('ICT_ORIGINAL_AGENT_SIGNALS')
    if not original:
        pytest.skip('Original neutral market loader and archive are private assets')
    loader = Path(original) / 'local-runtime/ict-native-edge-campaign-20261130/market.py'
    spec = importlib.util.spec_from_file_location('neutral_archive_market', loader)
    archive = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = archive
    spec.loader.exec_module(archive)
    frame = archive.readframe(archive.ARCHIVE)
    # The frozen loader's observed() expects integer nanoseconds. Some
    # pandas versions default to microsecond precision for parsed timestamps.
    frame['ts'] = frame['ts'].astype('datetime64[ns, UTC]')
    days, admission = archive.observed(frame)
    numeric_ids = {d: set(map(int, values)) for d, values in frame.groupby('day')['instrument_id'].unique().items()}
    case = dict(id='E04', record=dict(date='2026-04-22', iid=data['market_packet']['instrument_id'], cut=645))
    built = build_lookback(case, days, admission, numeric_ids)
    assert built == data['history']
    assert built['summary']['MN']['selected'] == 0
    assert built['summary']['W1']['selected'] == 3


@pytest.mark.parametrize('purpose', RETRIEVAL_NEEDS)
def test_native_offline_decision_matches_frozen_wire(frozen, purpose):
    library, data = frozen
    checkpoint = data['market_packet']
    legacy = dict(cut=checkpoint['cut'], market={'M1': checkpoint['market']['execution_market']['M1']},
                  release_events=[], prior={'idea': {'action': 'WAIT'}},
                  sources=[['old', 'short preview']], knowledge_hash='original-compact-receipt')
    if purpose == 'POSITION_MANAGEMENT':
        legacy['open'] = {'640': {'entry_plan': {}, 'legs': [], 'prior_management': []}}
        actions = ['HOLD', 'EXIT', 'TAKE_PARTIAL', 'MOVE_SL', 'MOVE_TARGET']
    else:
        legacy['state'] = {'status': 'FLAT'}
        actions = ['WAIT', 'NO_TRADE', 'REASSESS', 'SUBMIT']
    contract = {'actions': actions}
    packet, trace = reasoning.prepare_offline_decision(library=library, context=data['context'], history=data['history'],
        purpose=purpose, original_wire=legacy, base_prompt='Use the existing research contract.', action_contract=contract)
    message = json.loads(packet.read()['messages'][1]['content'])
    assert message['action_contract'] == contract
    assert message['legacy_gate'] == {k: v for k, v in legacy.items() if k not in ('sources', 'knowledge_hash')}
    assert message['market_context']['ohlc'] == data['history']['ohlc']
    assert message['dynamic_rag']['rules'] == data['versions'][purpose]['rows']
    assert message['dynamic_rag']['programs'] == data['versions'][purpose]['programs']
    assert trace['queries'] == data['versions'][purpose]['queries']
    assert trace['recovered_supplement'] == data['versions'][purpose]['recovered']
    assert trace['searched_rules'] == 2515
    assert not visible_receipt(packet)['execution_authorized']


def test_existing_reasoning_request_delivers_full_context_without_widening_schema(frozen, monkeypatch):
    library, data = frozen
    history = data['history']
    start, opening, high, low, close, end = history['ohlc']['M1'][-1]
    latest = dict(ts=start, open=opening, high=high, low=low, close=close, end=end)
    snapshot = dict(id='test-cutoff', as_of=end, setups=[], context={'MNQ': {
        'latest': latest, 'contract': history['contract'], 'active_levels': [], 'active_zones': [],
    }}, decision={'action': 'WAIT'})
    initial = dict(snapshot=snapshot, evidence={'bar-anchor': latest}, source_records=[], audit_notes=[])

    class Store:
        def snapshot(self, _):
            return deepcopy(snapshot)

        @contextmanager
        def readonly(self):
            yield None

    monkeypatch.setattr(reasoning.ai, 'packet', lambda *_: deepcopy(initial))
    store = Store()
    original = reasoning.prepare(store, snapshot['id'], include_prior=False)
    kwargs = dict(library=library, context=data['context'], history=history, purpose='INITIAL_SL')
    packet = reasoning.prepare(store, snapshot['id'], include_prior=False, full_context=kwargs, max_bytes=1_000_000)
    request = reasoning.request_body(packet, 'offline-test-model', 1000)
    delivered = json.loads(request['input'])
    assert delivered['full_context']['market']['ohlc'] == history['ohlc']
    assert delivered['source_records'] == data['versions']['INITIAL_SL']['rows']
    assert request['instructions'].startswith(reasoning.PROMPT)
    assert reasoning.wire_references(original) == reasoning.wire_references(packet)
    assert reasoning.wire_schema(original)['properties']['decision'] == reasoning.wire_schema(packet)['properties']['decision']
    assert 'full_context' not in original
    with pytest.raises(ValueError, match='PACKET_OVER_BUDGET'):
        reasoning.prepare(store, snapshot['id'], include_prior=False, full_context=kwargs, max_bytes=1024)


def test_future_and_mismatched_history_rejected(frozen):
    _, data = frozen
    history = deepcopy(data['history'])
    history['ohlc']['M1'][-1][-1] += 60
    history['summary']['M1']['last_end'] += 60
    with pytest.raises(ValueError, match='LOOKBACK_GRID_OR_OHLC'):
        check_market(history, history['cutoff'], history['contract'])
    history = deepcopy(data['history'])
    history['series_ids']['M1'][-1] = 'MNQ:' + history['contract'] + '1:M1:99'
    with pytest.raises(ValueError, match='CONTRACT_BARS'):
        check_market(history, history['cutoff'], history['contract'])
