# DATASET SNAPSHOT SPECIFICATION (PHASE 14)

**Module:** [snapshots.py](file:///Users/javedsayed/Downloads/trade/backend/app/market_data/institutional/snapshots.py) · Table: `dataset_snapshots`  
**Phase 13 Manifest Integration:** `ResearchExperimentManifest.dataset_snapshot_id`, `security_universe_version`, `corporate_action_version`, `data_provenance`

---

## 1. Snapshot Contract & Immutability Guarantee

- A `DatasetSnapshot` seals:
  1. Unique `snapshot_id` (duplicate creation attempts raise `ValueError("immutable and already exists")`, verified by `test_snapshot_immutability_reconciliation_and_manifest_integration`).
  2. Sorted `included_security_ids` from `SecurityMaster`.
  3. Exact `[date_start, date_end]` window.
  4. `source_checksums`, `security_universe_version`, `corporate_action_version`, and `constituent_version`.
  5. Honest `missing_data_report`, `completeness_score`, and SHA-256 `frozen_hash`.
- **Automatic Anti-Inflation Classification Guard**:
  - Even if a caller requests `requested_classification="POINT_IN_TIME_VERIFIED"`, `create_immutable_dataset_snapshot` forces downgrade to `SURVIVORSHIP_BIASED` or `PARTIALLY_VERIFIED` whenever `delisted_missing_count > 0`, `unverified_feeds_count > 0`, `completeness_score < 0.90`, or `official_constituents_verified == False`.

---

## 2. Persisted Production Snapshot (`SNAP-NSE-10Y-YAHOO-V1`)

| Field | Persisted Value |
| :--- | :--- |
| **`snapshot_id`** | `SNAP-NSE-10Y-YAHOO-V1` |
| **Date Range** | `2016-12-19` → `2026-12-11` |
| **Included Active Securities** | `47` (`SecurityMaster` active IDs) |
| **Completeness Score** | `0.7803` (`78.03%`) |
| **Enforced PIT Classification** | **`SURVIVORSHIP_BIASED`** (auto-downgraded from `POINT_IN_TIME_VERIFIED` request) |
| **Missing Data Report** | `delisted_missing_count=11` (`CADILAHC`, `DHFL`, `HDFC`, `IBULHSGFIN`, `INFRATEL`, `LTI`, `MINDTREE`, `MOTHERSUMI`, `PVR`, `RELCAPITAL`, `TATAMOTORS`), `unverified_feeds_count=2`, `official_constituents_verified=False`, `bse_cash_equities="UNVERIFIED (0 bars)"` |
| **`frozen_hash` (SHA-256)** | `2b4c3f7a86883cdf8ab2ae2199805695d129b555c1eaaca590d5638a8bbf5f00` |
| **Linked Governed Manifest** | `EXP-P14-MOMENTUM-SNAP-V1` (`replay_status = EXACT_MATCH`) |
