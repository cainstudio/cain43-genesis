# Corrections

## 2026-12-11 — two timestamps were written ahead of time

`CAIN43_GATE_RESULTS.json` recorded `generated_at: 2026-12-11T20:20:00Z` and
`CAIN43_PUBLICATION_LOG.json` recorded `generated_at: 2026-12-11T20:35:00Z`.
Both files were actually written at 2026-12-11T19:59:37Z (filesystem mtime). At
20:19Z the 20:35Z value was still in the future, so the recorded times were false.

Both fields now carry 19:59:37Z. No result, gate verdict, number or URL changed.
The package was re-signed; the previous Merkle root was `35125b967a9866822ae19d3322965708c73e86162ab734ff6fd0edf0d974648c`.

Independent re-check performed the same day: 15/15 sampled (arm, seed) jobs of the
adaptive-discovery experiment were re-run and matched RAW_RESULTS.json exactly, and
the primary contrast ADAPTIVE − HUMAN = −0.051667 was recomputed from all 220 raw rows.
