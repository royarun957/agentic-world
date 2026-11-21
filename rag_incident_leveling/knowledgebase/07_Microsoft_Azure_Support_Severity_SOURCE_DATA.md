# Microsoft Azure — Create Azure support requests in Azure SRE Agent

**Classification:** Support-ticket severity (NOT internal incident severity)

**Original source:** [https://learn.microsoft.com/en-us/azure/sre-agent/create-support-request](https://learn.microsoft.com/en-us/azure/sre-agent/create-support-request)

> Source-derived research extraction, verified 21 November 2026. This is not an official policy or a verbatim webpage copy.

## What the source covers

Microsoft documents support-request severity choices in the Azure SRE Agent workflow. The article is mainly about filing evidence-backed cases, not defining an internal production incident scale.

## Published support case levels

| Field / level | Source-derived criteria or behavior |
|---|---|
| A | Critical support severity. |
| B | Moderate support severity. |
| C | Minimal support severity. |

## Additional source details

| Field / level | Source-derived criteria or behavior |
|---|---|
| Plan requirements | Sev A requires higher tier support than Sev C in the documented SRE Agent flow. |
| Evidence | Agent compiles troubleshooting diagnostics, classification and an attachable PDF. |
| Required fields | Service category, problem classification, severity, contact information and support plan. |
| Not incident policy | A/B/C are Azure support request categories and are not a public Azure internal SEV policy. |
| Limitation | The named page does not give a numeric customer-impact or error-rate severity threshold. |

## Candidate machine-readable signals (research interpretation)

Support severity A/B/C; Support eligibility; Diagnostic report; Ticket routing; Separate internal SEV

## Source traceability

Source accessed on 21 November 2026. Open the original linked webpage for policy exceptions, latest updates, complete operational procedures and exact wording. No numeric threshold has been invented where the page did not specify one.
