# CDEBite: Executive Insights and Recommendations
 
**Reporting period:** October 2026
**Source:** dbt star schema (`CDEBITE_DEV.MARTS`)
**Data coverage:** 15,500 orders, 12,402 deliveries, 17,327 payment attempts, 662 support refund tickets, 3,472 courier shifts and 157,563 telemetry events
 
## Executive Summary
 
- **Profitability:** Porto, Lisbon and Braga are margin-positive. Coimbra records a net loss of €366.49, with courier costs absorbing 86.3% of platform revenue.
- **Service levels:** Courier transit delay is the largest cause of missed 45-minute SLAs, affecting 39.56% of all orders.
- **Promotions:** Promotional spend totalled €20,863 across five codes. Eligibility and geographic targeting controls should be reviewed.
- **Data quality:** Gaps in order timestamps and funnel tracking limit SLA reporting and conversion analysis.
 
---
 
## 1. Profitability and Unit Economics
 
| City | Total Orders | Delivered | Cancellation Rate | Platform Revenue (€) | Promo Cost (€) | Courier Cost (€) | Refund Cost (€) | Net Margin (€) | Courier Cost / Revenue |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Porto | 4,338 | 3,451 | 7.12% | 64,444.42 | 5,753.13 | 44,607.98 | 4,216.67 | 9,865.99 | 69.2% |
| Lisbon | 4,609 | 3,715 | 6.70% | 66,577.52 | 6,600.02 | 48,236.01 | 4,121.86 | 7,619.16 | 72.5% |
| Braga | 4,073 | 3,250 | 7.59% | 60,119.66 | 5,157.83 | 45,176.49 | 3,174.85 | 6,609.89 | 75.1% |
| Coimbra | 2,480 | 1,986 | 6.90% | 36,883.66 | 3,352.19 | 31,818.53 | 2,079.08 | (366.49) | 86.3% |
 
### Key Findings
 
- **Coimbra is loss-making at contribution level.** Its courier cost ratio is 86.3%, compared with 69.2% in Porto. The likely driver is fixed shift guarantees combined with low order density per active courier shift.
- **Porto is more profitable than Lisbon on lower volume.** Porto's net margin is €2,247 higher, supported by a lower courier cost ratio (69.2% vs. 72.5%) and lower promotional spend (€5,753 vs. €6,600).
- **Braga has the highest cancellation rate (7.59%)**, resulting in forgone commission and potentially wasted dispatch capacity.
 
### Recommendations
 
1. **Align Coimbra courier staffing with demand.** Pilot demand-based scheduling or per-delivery pay in low-density off-peak periods. Reducing the courier cost ratio to approximately 70% would improve monthly margin by an estimated €5,500–€6,000, assuming revenue and service levels hold.
2. **Conduct a root-cause analysis of Braga cancellations**, including courier assignment timeouts and merchant stock availability.
 
---
 
## 2. Delivery Performance and SLA Compliance
 
| Classification | Orders | Share of All Orders | Avg. Prep (min) | Avg. Transit (min) | Avg. Total (min) |
|---|---:|---:|---:|---:|---:|
| Courier transit delay | 6,132 | 39.56% | 19.8 | 31.9 | 56.9 |
| On time (45 minutes or less) | 5,361 | 34.59% | 13.9 | 18.2 | 36.8 |
| Incomplete timestamps | 2,000 | 12.90% | 18.0 | n/a | n/a |
| Cancelled | 1,098 | 7.08% | n/a | n/a | n/a |
| Queue or dispatch delay | 756 | 4.88% | 28.0 | 16.7 | 50.3 |
| Combined prep and transit delay | 100 | 0.65% | 29.8 | 30.4 | 65.1 |
| Restaurant prep delay | 53 | 0.34% | 33.1 | 15.1 | 53.6 |
 
### Key Findings
 
- **Courier transit is the primary bottleneck.** Transit-delayed orders average 31.9 minutes in transit, compared with 18.2 minutes for on-time orders. Restaurant preparation alone accounts for only 0.34% of orders.
- **Late delivery persists outside peak hours.** Late rates range from approximately 51% to 60% in both peak and off-peak periods across all four cities. Porto performs worst (60.32% off-peak, 58.50% peak; average 48–49 minutes).
- **2,000 orders (12.90%) lack complete lifecycle timestamps**, limiting SLA measurement and dispute verification.
 
### Recommendations
 
1. **Improve last-mile efficiency.** Review delivery radius limits, batching and routing, prioritising Porto (approximately 60% late) and Coimbra (58.6% late).
2. **Strengthen milestone tracking.** Capture `picked_up_at` and `delivered_at` server-side at each status transition, with GPS geofencing as a fallback.
 
---
 
## 3. Promotions and App Funnel Analytics
 
| Promo Code | Discount Cost (€) |
|---|---:|
| `VIP25` | 4,365 |
| `WEEKEND5` | 4,231 |
| `SAVE20` | 4,148 |
| `LUNCH10` | 4,124 |
| `WELCOME15` | 3,996 |
 
### Key Findings
 
- **Repeat ordering is very high among redeemers (99.3%–99.7%).** This does not by itself show that promotions caused the repeat orders.
- **Targeting controls appear to be unenforced.** `LUNCH10` is intended for Coimbra, yet its €4,124 cost exceeds Coimbra's total promotional cost of €3,352. `WELCOME15` and `SAVE20` are also reported as heavily redeemed by existing customers.
- **Funnel instrumentation is incomplete.** All 15,500 sessions in `app_events` (5,240 Android, 5,191 web, 5,069 iOS) show conversion to `order_placed`. The export therefore appears to exclude non-converting and abandoned-cart sessions.
 
### Recommendations
 
1. **Enforce promotion eligibility at checkout.** Restrict `WELCOME15` to first orders, validate `target_city`, and review minimum basket values for `VIP25` and `LUNCH10`.
2. **Capture the full customer funnel.** Stream `app_opened`, `restaurant_viewed`, `item_added` and `checkout_started` events for all iOS, Android and web sessions, including those that do not convert.