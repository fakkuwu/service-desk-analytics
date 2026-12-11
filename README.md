# IT Service Desk Analytics

**Where should a help desk lead focus improvement work?** Password resets create the most tickets, while hardware issues account for nearly half of all reopened cases. This Power BI report separates those two problems so a lead can decide where self-service or better troubleshooting would help.

[Power BI report](ServiceDeskAnalytics.pbix) · [PostgreSQL analysis](helpdesk_analytics.sql) · [DAX measures](Measures.dax) · [Report builder](build_report.py)

All 622 tickets are simulated. They cover eight departments and four technicians from September 1, 2025 through November 27, 2026. The final month is partial.

![Power BI Overview with monthly volume, issue counts and department filter](screenshots/overview.png)

## What the service desk could try next

| Finding | Follow-up |
|---|---|
| Password resets and lockouts generated **130 tickets**. Of 128 resolved cases, **91.4%** closed on first contact. | Pilot a guided account recovery flow and track requests per month. |
| Hardware accounted for **7 of 15 reopens**. Its reopen rate was **8.1%**, compared with **2.4%** overall. | Review those seven cases for recurring faults and add a check before closing hardware tickets. |
| Critical tickets averaged **1.3 hours** to resolve and low urgency tickets averaged **5.1 hours**. | Compare elapsed time against service targets before drawing conclusions about compliance. |
| **91 tickets** explicitly recorded no troubleshooting attempt. | Test short troubleshooting prompts at intake and measure their effect on repeat requests. |

These results describe the simulation. Resolution time includes waiting time and cannot measure technician effort on its own.

## Resolution performance

The urgency chart measures elapsed hours. First-contact resolution (FCR) and reopen rates use resolved tickets as their denominator. The workload table shows the distribution of open and resolved tickets across technicians.

![Resolution time, first-contact resolution, reopens and technician workload](screenshots/resolution.png)

## Data quality

The two extracts contain 622 unique ticket IDs each. All matched. The seven unresolved tickets include four open and three in progress. Their resolution times stay blank. The literal response **None** is a valid answer in Steps Tried.

![Intake audit, reopened share and user troubleshooting actions](screenshots/quality.png)

## Model and verification

The [intake extract](form_responses_tickets.csv) and [resolution extract](ticket_resolution_log.csv) were reconstructed from the original embedded Power BI model. They reproduce the report fields without email addresses. Because both extracts come from the joined model, their agreement cannot independently establish the completeness of the original source systems.

The Python build joins on Ticket ID with one-to-one validation. **Tickets** has one row per ticket. **Calendar** has 453 continuous dates and filters Tickets through an active one-to-many relationship on Submitted Date. **Data Quality** is a disconnected snapshot of import checks.

| Measure | Result |
|---|---:|
| Total tickets | 622 |
| Resolved tickets | 615 |
| Open backlog | 7 |
| First-contact resolution | 393 / 615 = 63.9% |
| Mean resolution time | 3.5 hours |
| Median resolution time | 2.0 hours |
| Reopen rate | 15 / 615 = 2.4% |
| Tried nothing first | 91 / 622 = 14.6% |

All three screenshots come from Power BI Desktop on Windows. The Finance filter produced 95 tickets, 65.3% FCR and zero backlog. Clearing the filter restored the overall totals. PostgreSQL independently reproduced all eight displayed metrics. PBIXRay confirmed the revised report retained every value in the three original model tables.

## Run locally

Download the PBIX and open it in Power BI Desktop. All data is embedded. To rebuild, close the report and run these commands from the project directory using Python 3.12 or later.

```shell
python -m pip install -r requirements.txt
python build_report.py
python verify.py
```

To reproduce the six SQL analyses, connect to a PostgreSQL database where you can create temporary tables. Run the following from the same directory, replacing the database name as needed.

```shell
psql -d postgres -v ON_ERROR_STOP=1 -f helpdesk_analytics.sql
```

The SQL script uses temporary objects only. The Python build uses [pbix-mcp](https://github.com/d0nk3yhm/pbix-mcp). The verification script uses PBIXRay to inspect the saved model.
