# AWS Well-Architected — Prioritize operational events based on business impact

**Classification:** Operational event prioritization; not AWS internal SEV policy

**Original source:** [https://docs.aws.amazon.com/wellarchitected/latest/framework/ops_event_response_prioritize_events.html](https://docs.aws.amazon.com/wellarchitected/latest/framework/ops_event_response_prioritize_events.html)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

AWS recommends classifying operational events by two independent dimensions: impact and urgency. It provides a sample 3x3 priority matrix.

## Source impact categories

| Field / level | Source-derived criteria or behavior |
|---|---|
| High | Many users or staff; major monetary/reputational harm; safety injury. |
| Medium | Groups of users or staff; moderate financial or reputational consequences. |
| Low | Individuals affected or limited organizational damage. |

## Source urgency categories

| Field / level | Source-derived criteria or behavior |
|---|---|
| High | Rapidly growing damage, time-sensitive work, imminent escalation or important stakeholder group. |
| Medium | Damage accumulates over time or one particularly important group is affected. |
| Low | Only marginally worsening harm, or non-time-sensitive work. |

## Example priority matrix - columns are impact

| Field / level | Source-derived criteria or behavior |
|---|---|
| Urgency High | High impact = Critical; Medium impact = Urgent; Low impact = High. |
| Urgency Medium | High impact = Urgent; Medium impact = High; Low impact = Normal. |
| Urgency Low | High impact = High; Medium impact = Normal; Low impact = Low. |

Implementation

| Field / level | Source-derived criteria or behavior |
|---|---|
| Automation                       AW | S suggests integrating and automating categorization in response plans where practical. |
| Not an internal policy           Th | is is an illustrative Well-Architected example, not AWS incident SEV definitions. |

## Candidate machine-readable signals (research interpretation)

Impact category; Urgency category; Safety / financial / reputation; SLA/time sensitivity; Matrix output

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
