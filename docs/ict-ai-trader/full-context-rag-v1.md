# ICT-AI-v1.0-FullContext-RAG in AgentSignals

The original Version E research remains sealed at commit `73884b0ed0e6a0dba486c2fafef4ee5831b31041` and tag `ICT-AI-v1.0-FullContext-RAG`. The AgentSignals release is based on protected Knowledge Library commit `fafc6271b2c8fcf0ac9db0f34a9e67b7962310a7`, which includes native Shadow dashboard and the current reasoning-reference constraints.

## Offline integration

The existing read-only Knowledge Library has an explicit `FullContextLibrary` research view. It reads the exact 2,515-rule Version E database and the 73 overlay passage bundles from verified local assets. The 57 P0 candidates and 16 TP study records retain their original scope and review status. The contextual retriever uses the frozen BM25 question routing and complete timestamped source delivery. The eight Version E TP needs remain identical. Other decision purposes add one intent-specific query with closed, same-contract evidence parents.

The expanded lookback calls the existing Market State Engine. Target depths are MN 12, W1 26, D1 60, H4 120, H1 240, M15 192, M5 288 and M1 720, totaling 1,658 completed bars. Missing history and unverified dated-contract labels remain explicit. Same-ID observations, formation times and completed candles are required. Range anchors, equilibrium, liquidity geometry and post-formation touches remain context for interpretation. The prompt separates the higher-timeframe draw, session objective, intervening liquidity and executable target.

- `reasoning.prepare(..., full_context=...)` is the opt-in native offline advisory path. Its arguments are the `FullContextLibrary`, a previously admitted causal retrieval context, the matching closed lookback and a decision purpose. The ordinary route and strict typed entry/SL/TP contract stay in place. The extra history aids context and never creates new authorized price anchors. Oversized enriched packets fail without trimming delivered records.
- `reasoning.prepare_offline_decision(...)` enriches the existing experimental cadence checkpoint for narrative, bias, DOL, strategy, entry qualification and price, initial SL, TP, WAIT, NO_TRADE and position management. It keeps existing actions, state, event information and watches. Response intake and any fills remain the responsibility of the existing replay gate and simulator. Management does not enable the application position gate or change stop policies.

No provider calls, order submission, flag changes or release deployment are required for reproduction. E was a TP study. The integrated entry, stop and management paths have packet and contract tests. Their performance has yet to be measured.

## Reproduction

Use `tests/test_ict_full_context_rag.py` with the original private Version E evidence. Set `ICT_FULL_CONTEXT_FIXTURE_DIR` to the directory containing the frozen `knowledge-2515.sqlite`, `knowledge-supplement.json.gz` and sealed E04 context parity fixture. Set `ICT_ORIGINAL_AGENT_SIGNALS` to the original integration checkout with the neutral archive loader and verified MNQ input. The first two asset hashes are pinned by `FullContextLibrary`. The supplement contains licensed source passages and stays local. It can be recovered from the original verified E retriever using `library.rule()` over its 57 candidate and 16 recovered IDs, with the original candidate links and recovered-video groups. Hash checks reject other library versions.

```sh
export PYTHONPATH="$PWD/tools/offline_test_runtime"
python -m pytest -q -p no:cacheprovider tests/test_ict_*.py tests/test_directional_ict_pipeline.py
```

The private parity fixture compares selected rules, complete passages, program references and original queries across eleven decision purposes. The focused archive test regenerates the exact E04 prefix via the shipped app engine. The prior sealed A–E results are part of the private Version E evidence, with the original commit and archive manifests as the recovery reference.

## Release gate

The main implementation repository is `GaworO/AgentSignals`. Publish and independently verify the integrated tag only after the owner has made that repository private. Keep private model journals, licensed source passages, market archives and local release bundles outside Git. The 40-fill fixed-TP diagnostic is a separate follow-on after private remote verification.
