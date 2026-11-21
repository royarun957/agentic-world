# GitLab — Incident management and severity

**Classification:** Published production incident policy

**Original source:** [https://handbook.gitlab.com/handbook/engineering/infrastructure-platforms/incident-management/](https://handbook.gitlab.com/handbook/engineering/infrastructure-platforms/incident-management/)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

GitLab severity assignment takes customer impact OR internal business impact. The policy emphasizes ongoing adjustment as evidence emerges and tracking peak severity.

## Published four-level impact model

| Field / level | Source-derived criteria or behavior |
|---|---|
| S1 Critical | Very high customer impact OR severe probable business damage; major outage, data loss, serious security exposure; immediate broad response. |
| S2 High | Significant customer operational disruption OR elevated business risk; partial outage or core workflow disruption; coordinated response. |
| S3 Medium | Moderate user operational friction OR mild internal business damage; modest slowdown or noncritical dysfunction; redirect resources as needed. |
| S4 Low | Low user impact OR minimal business effects; workaround or still-usable degradation; standard handling. |

## Source decision behavior

| Field / level | Source-derived criteria or behavior |
|---|---|
| OR test | Customer impact and internal GitLab business impact independently qualify a severity. |
| Historical maximum | Severity should reflect the maximum impact reached during the incident, even after mitigation. |
| Alert versus incident | Individual alert priorities do not dictate incident severity. |
| Reliability signal | SLO breaches help distinguish partial disruption from lesser degradation. |
| Reviews | S1 and S2 require post-incident review. |
| Adjustment | Initial classification can be revised when evidence changes. |

## Candidate machine-readable signals (research interpretation)

Customer-impact severity; Business-impact severity; SLO violation; Critical security and data events; Peak-impact history

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
