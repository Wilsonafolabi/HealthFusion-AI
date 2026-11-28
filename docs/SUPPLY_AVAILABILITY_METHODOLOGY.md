# Supply Availability Intelligence Methodology
- **Contextual Proxies (`OBSERVED_DATASET_RESULT`):** Evaluates 2024 Q4 ICU occupancy, ED 4-hour turnaround, elective waits, bed density, and per-capita spending strictly as operational-pressure proxies?never as direct medicine availability or stockouts.
- **Measured Inventory Analysis (`USER_SUPPLIED_OPERATIONAL_DATA`):**
  - Reconciliation: `expected_closing = opening_stock + quantity_received - quantity_consumed - quantity_expired - quantity_damaged`.
  - Coverage Days: `closing_stock / average_daily_consumption` (when `average_daily_consumption > 0`).
  - Reorder Alert: `closing_stock <= reorder_level` or `stock_coverage_days <= supplier_lead_time_days`.
  - Stockout Indicator: `closing_stock <= 0` evaluated exclusively on validated records with measured `closing_stock`.
