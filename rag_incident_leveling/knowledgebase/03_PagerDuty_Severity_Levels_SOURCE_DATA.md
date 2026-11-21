# PagerDuty — Incident response severity levels

**Classification:** Published five-level incident severity framework

**Original source:** [https://docs.pagerduty.com/ops-guides/incident-response-guide/severity-levels](https://docs.pagerduty.com/ops-guides/incident-response-guide/severity-levels)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

PagerDuty documents five severity levels, representative situations, and expected response paths. It recommends specific and preferably metric-driven definitions.

## Source severity and response table

| Field / level | Source-derived criteria or behavior |
|---|---|
| SEV-1 | Widespread major impact, prolonged severe function failure or customer-data exposure; full major response, stakeholder/public updates. |
| SEV-2 | Critical impairment for many users, such as incident actions or notification delivery becoming unreliable; major incident response and incident commander. |
| SEV-3 | Partial failure or imminent risk requiring rapid owner response; high-urgency paging, mitigation and close monitoring. |
| SEV-4 | Small operational degradation without preventing customer use; low-urgency service-owner page. |
| SEV-5 | Cosmetic or nonurgent bug without user-function impact; ticket routed to the owner. |

## Operational rules

| Field / level | Source-derived criteria or behavior |
|---|---|
| Major incident boundary | SEV-1 and SEV-2 are the default major incident categories. |
| When uncertain | Select the more severe plausible level initially; refine later. |
| Escalation flexibility | Incident commander may initiate coordinated response for lower-severity incidents. |
| Policy specificity | Implement organization-specific measurable percentages/metrics; examples are deliberately generic. |

## Candidate machine-readable signals (research interpretation)

Customer % impacted; Critical system impairment; Data exposure / SLA breach; Incident-commander escalation; Risk of deterioration

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
