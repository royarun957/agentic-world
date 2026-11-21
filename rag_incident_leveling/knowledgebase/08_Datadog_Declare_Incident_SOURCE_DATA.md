# Datadog — Declare an incident

**Classification:** Product incident declaration settings; customizable levels

**Original source:** [https://docs.datadoghq.com/incident_response/incident_management/investigate/declare/](https://docs.datadoghq.com/incident_response/incident_management/investigate/declare/)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

Datadog provides incident declaration tools with configurable severity levels. Its published default spans SEV-1 through SEV-5 and can be tailored.

## Published declaration schema

| Field / level | Source-derived criteria or behavior |
|---|---|
| SEV-1 | Highest default severity in the incident declaration configuration. |
| SEV-2 to SEV-4 | Intermediate default options; concrete thresholds are set by the organization. |
| SEV-5 | Lowest default severity in the default configuration. |
| Customization | Count and definitions of severity levels are user-configurable. |

## Incident declaration process

| Field / level | Source-derived criteria or behavior |
|---|---|
| When to declare | Actual or probable customer issue, or an internal emergency that benefits from coordination. |
| If undecided | Notify collaborators and increase severity when evidence requires it. |
| Core fields | Incident title and severity are required; incident commander and further fields can be configured. |
| Source limitation | The page explains product configuration; it does not prescribe universal thresholds. |

## Candidate machine-readable signals (research interpretation)

SEV level; Incident title; Commander / ownership; Impact evidence; Custom field requirements

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
