# Bounded try: Local ACI (M4), validation year 2024 only

M4 = ACI on residuals re-centred and re-scaled by the last `local_hours` residuals known at issue
time (src/conformal.py, method "local"). Compared on 2024 with plain ACI (M2), mean over 15
regions, bolt-small forecasts. 2025 was not looked at for this variant.

| source | method | coverage | worst-week | width / demand |
|---|---|---|---|---|
| official | M2 80% | 0.799 | 0.576 | 0.100 |
| official | M2 85% | 0.849 | 0.636 | 0.117 |
| official | M4 (168 h) 80% | 0.798 | 0.600 | 0.119 |
| official | M4 (72 h) 80% | 0.799 | 0.621 | 0.125 |
| hybrid B | M2 80% | 0.799 | 0.590 | 0.098 |
| hybrid B | M2 85% | 0.849 | 0.657 | 0.116 |
| hybrid B | M4 (168 h) 80% | 0.799 | 0.599 | 0.118 |
| hybrid B | M4 (72 h) 80% | 0.798 | 0.623 | 0.130 |

M4 raises worst-week coverage only by widening the band, and ACI simply run at 85% gets a
higher worst week at the same or smaller width for every source. Decision: M4 dropped; the
paper is reframed around the hybrid and the bad-week finding.
