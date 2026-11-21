# ServiceNow — Define priority lookup rules

**Classification:** ITSM impact-urgency priority configuration

**Original source:** [https://www.servicenow.com/docs/r/it-service-management/incident-management/def-prio-lookup-rules.html](https://www.servicenow.com/docs/r/it-service-management/incident-management/def-prio-lookup-rules.html)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

ServiceNow documents administrator-managed rules mapping incident impact and urgency to a computed priority. This is a configurable framework, not a single universal SEV policy.

## Data lookup rule fields

| Field / level | Source-derived criteria or behavior |
|---|---|
| Impact | Extent of influence on business processes. |
| Urgency | How long action can be delayed before consequential business harm occurs. |
| Priority | Calculated response ordering derived from selected impact and urgency. |
| Application | Scope in which the rule is available. |
| Active | Whether the specific rule is enabled. |
| Order | Rule precedence when multiple lookup rules might apply. |

## Configuration governance

| Field / level | Source-derived criteria or behavior |
|---|---|
| Who configures | Administrators and data lookup administrators. |
| Policy ownership | Responders do not edit lookup rules ad hoc during individual incidents. |
| Result variability | The page describes configurable lookups, not one fixed globally applicable matrix. |

## Candidate machine-readable signals (research interpretation)

Impact category; Urgency category; Priority mapping version; Rule order; SLA association

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
