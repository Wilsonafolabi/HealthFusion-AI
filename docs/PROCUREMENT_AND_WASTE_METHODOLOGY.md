# Procurement & Avoidable Wastage Methodology
- **Procurement (`src/procurement/procurement_analysis.py`):** Evaluates ordered vs received quantities, unfulfilled backorders (`max(0, ordered - received)`), order fill rate, delivery delay (`actual_delivery_date - expected_delivery_date`), supplier on-time delivery rate, unit price dispersion across uploaded orders (without claiming baseline savings), and supplier concentration HHI.
- **Wastage (`src/waste/waste_analysis.py`):**
  - Double-Counting Safeguard: Detects and excludes `quantity_discarded` when it repeats `quantity_expired + quantity_damaged`.
  - Denominator Rule: Uses `quantity_purchased` when `quantity_purchased >= quantity_consumed + waste_quantity > 0`; otherwise uses `quantity_consumed + waste_quantity` and discloses the denominator breakdown explicitly.
  - Financial Waste: `waste_quantity * unit_cost_usd`.
