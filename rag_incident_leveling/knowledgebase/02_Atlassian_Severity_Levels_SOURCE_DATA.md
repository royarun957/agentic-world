# Atlassian — Understanding incident severity levels

**Classification:** Published incident severity guidance

**Original source:** [https://www.atlassian.com/incident-management/kpis/severity-levels/](https://www.atlassian.com/incident-management/kpis/severity-levels/)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

Atlassian presents a three-level SEV scale based on customer and business impact; urgent higher-severity incidents involve on-call responders.

## Published 3-level model

| Field / level | Source-derived criteria or behavior |
|---|---|
| SEV 1 | Very high business impact; service inaccessible to all users, customer information loss, or confidentiality breach. |
| SEV 2 | Substantial impact; subset of customers unable to access service or primary workflows impaired. |
| SEV 3 | Small impact; inconvenience, tolerable slowdown, or available workaround. |

## Response and interpretation

| Field / level | Source-derived criteria or behavior |
|---|---|
| SEV 1/2 | On-call response is expected outside normal business hours. |
| SEV 3 | Can commonly be handled during working hours. |
| Severity vs priority | Severity estimates damage/impact; priority represents how urgently to act. |
| Examples are not | The article mentions different customer proportions as illustrations, not universal percentage |
| thresholds | cutoffs. |

## Candidate machine-readable signals (research interpretation)

Affected customers (absolute and fraction); Critical feature unavailable; Workaround available; Data loss / privacy override

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
