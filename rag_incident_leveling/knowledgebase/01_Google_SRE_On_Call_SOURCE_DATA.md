# Google SRE — On-call and escalation guidance

**Classification:** SRE guidance (not a numbered severity policy)

**Original source:** [https://sre.google/workbook/on-call/](https://sre.google/workbook/on-call/)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

Google SRE describes on-call responsibilities and how operational alerts reach responders. Its value for incident leveling is the operational escalation model, not a universal SEV1-SEV5 table.

## Operating model

| Field / level | Source-derived criteria or behavior |
|---|---|
| Primary on-call | First responder diagnoses, mitigates, or escalates production problems. |
| Escalation | Escalate when incident complexity, ownership, or urgency exceeds responder capacity. |
| Reliability linkage | Alerts should correspond to actionable service reliability or user-impact problems. |
| Severity numbering | No universal SEV1-SEV5 criteria specified on this source page. |

## Information to capture

| Field / level | Source-derived criteria or behavior |
|---|---|
| Affected service | Service or product with failing behavior. |
| Trigger | Monitoring signal or customer report requiring action. |
| Operational context | On-call owner, escalation target, runbook, current mitigation. |
| Customer impact | Measured symptoms and user-facing consequences where available. |

## Candidate machine-readable signals (research interpretation)

SLO / error-budget burn; Page-worthy production failure; Service owner and secondary escalation; Evidence attached to incident

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
