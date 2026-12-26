# 13. Low level and interop

## 13.3 Raw memory for systems code (P3, M)

**In short:** pointer access exists only inside the standard library. On chips `reg_read` and `reg_write` cover the registers. An `unsafe` block, which tools can list, would open the rest to user programs. In doubt: every use of it takes away from the promise of safety, and nothing has asked for it yet.
