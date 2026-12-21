# Incident Escalation & Support SLA Policy

## Severity Matrix & Response Targets
Every incoming IT and SaaS ticket is classified into one of four operational severity levels:

| Severity | Priority | Definition | Target First Response SLA |
| :--- | :--- | :--- | :--- |
| **P1** | `critical` | Production outage, HTTP 502/503 across regions, database down, data loss, company-wide SSO lockout, or suspected security breach / credential leak. | **< 15 minutes** (24/7 PagerDuty) |
| **P2** | `high` | Major workflow degraded or team blocked with no viable workaround. | **< 1 hour** (24/7 On-Call) |
| **P3** | `medium` | Single-user issue, routine IT/SaaS troubleshooting, or known bug with workaround. | **< 4 business hours** |
| **P4** | `low` | General how-to question, access inquiry, or cosmetic issue. | **< 1 business day** |

## Mandatory Immediate Human Escalation
AI automation is strictly prohibited from auto-closing **P1 Critical** incidents. Tickets matching any of the following conditions **MUST be escalated immediately to On-Call SRE or Security Ops**:
- Production API outages, multi-region HTTP 502/503/504 spikes, or primary database unavailability.
- Suspected security breaches, leaked API/AWS credentials, compromised admin accounts, or unauthorized data exposure.
- Data corruption, accidental production table deletion, or billing pipeline failures dropping live customer transactions.

## Support Hours
- **P1 Critical & P2 High:** Covered **24/7/365** by the on-call SRE and Security rotation.
- **P3 Medium & P4 Low:** Covered **Monday–Friday, 08:00–20:00 UTC** (excluding company holidays). Routine P3/P4 tickets covered by Knowledge Base SOPs may be auto-resolved immediately 24/7.
