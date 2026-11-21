# MIT Open Learning — Platform Engineering incident response policy

**Classification:** Published production incident response policy

**Original source:** [https://engineering.ol.mit.edu/policies/incident-response/](https://engineering.ol.mit.edu/policies/incident-response/)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

MIT Open Learning publishes a concrete four-level severity table with examples and acknowledgement targets, plus incident roles and a response procedure.

## Published incident severity and acknowledgement targets

| Field / level | Source-derived criteria or behavior |
|---|---|
| SEV1 | Production unusable for most people, data loss/corruption or confirmed security issue. Acknowledge within 15 minutes at any hour. |
| SEV2 | Major feature unusable or badly degraded for many people with no realistic workaround. Acknowledge within 1-2 hours at any hour. |
| SEV3 | Feature issue for a subset or a usable workaround. Acknowledge by next business day. |
| SEV4 | Small/minor issue with little user impact. Acknowledge within 2 business days. |

## Source procedures

| Field / level | Source-derived criteria or behavior |
|---|---|
| When to open | Unmitigated production problem beyond five minutes or any suspected security issue. |
| Who decides severity | Incident leader during triage; change level if impact changes. |
| Comms | SEV1/2 update the public status page through incident milestones. |
| Aftercare | Every SEV1 needs a blameless postmortem; SEV2 at leader discretion. |
| Postmortem due | Within five business days of resolution where required. |
| Security | Confirmed security incident triggers security-office notification and evidence preservation. |

## Candidate machine-readable signals (research interpretation)

Availability impact; Subset of users; Workaround; Security event; Acknowledge deadline; Elapsed unmitigated time

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
