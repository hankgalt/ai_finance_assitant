---
status: accepted
---

# ADR-021: Conservative M2 calculation and portfolio policy

Use Decimal arithmetic under the versioned M2 calculation policy, with half-even output rounding and explicit coverage for missing inputs. The initial release rejects negative quantities because no short-position model has been approved. It never combines currencies without an identified FX conversion set; absent that set, valuation, allocation, expense, concentration, and diversification results remain partitioned by currency. The diversification heuristic is holding-value HHI plus effective holding count, reported with coverage and an explicit limitation that it is not a correlation, volatility, suitability, or risk score. These choices favor reproducibility and truthful partial results over invented conversions or implied financial judgment.
