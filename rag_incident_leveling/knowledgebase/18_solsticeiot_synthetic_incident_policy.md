# SolsticeIoT — Incident Severity and Leveling Policy (SYNTHETIC)

> **FICTIONAL TEST DATA — NOT AN ACTUAL COMPANY POLICY.** This document was generated for incident-leveling prototypes, training, and evaluation. Company name, thresholds, SLAs, escalation rules, and examples are invented.

**Policy ID:** DEMO-INC-018  
**Industry:** IoT operations  
**Severity scale:** SEV-A-SEV-E (first level is most severe)  
**Version:** 1.0 (synthetic)  
**Primary critical workflow:** device connectivity  
**Primary impact metric:** device command success

## 1. Purpose and scope

Classify production incidents affecting customer-facing device connectivity. Severity is based on demonstrated customer/business impact, not merely the alert priority. Classifications are reevaluated as evidence changes.

## 2. Severity classification matrix

This policy uses a **device fleet reliability** approach. Percentage values represent a fraction of active attempts in the affected population during a rolling **5-minute** window, compared with a healthy baseline.

| Level | Illustrative impact trigger | Meaning | Acknowledge target | Update cadence |
|---|---|---|---|---|
| SEV-A | >= 35% of active device command success attempts affected | Broad outage or integrity/safety issue | 5 minutes | 15 minutes |
| SEV-B | 10-35% of active device command success attempts affected | Major functionality severely degraded | 10 minutes | 30 minutes |
| SEV-C | 3-10% of active device command success attempts affected | Partial degradation with meaningful customer effect | 20 minutes | 60 minutes |
| SEV-D | < 3% of active device command success attempts affected | Limited or workaround-available impairment | 1 hour | 4 hours |
| SEV-E | No measurable customer impact of active device command success attempts affected | Cosmetic or preventative issue | next business day | weekly review |

**Interpretation:** Treat these thresholds as illustrative training fixtures; they are not industry-standard thresholds and must not be applied to live systems without approval.

## 3. Inputs required by the policy engine

- `affected_attempts`, `total_attempts`, `impact_percentage`, and sampling window (`5m`).
- Baseline and current success rate for **device command success**.
- Blast radius: affected tenants, cohorts, regions, cities, or sites; example scope **one city**.
- Workflow criticality and customer-facing vs internal-only impact.
- Duration, recent deploy/change context, and workaround availability.
- Integrity or security indicators, and confidence in the measurements.

### Suggested computation

```text
impact_percentage = 100 * affected_attempts / max(total_attempts, 1)
if total_attempts < minimum_sample_count:
    return NEEDS_HUMAN_REVIEW
level = most_severe_matching_threshold(impact_percentage)
if integrity_or_safety_override:
    level = highest_severity
```

The example calculation is intentionally simplified: denominator selection, minimum samples, and baseline validation should be defined by the service owner.

## 4. Overrides and escalation rules

- **Integrity/security/safety:** suspected sensitive data exposure, irreversible data loss, or unsafe outcomes overrides ordinary error-rate classification.
- **Multi-region:** simultaneous critical workflow impact in more than one region requires incident commander review.
- **Degradation persistence:** if the condition continues through three consecutive evaluation windows, notify the next escalation tier.
- **Uncertain signal:** mark `NEEDS_HUMAN_REVIEW` rather than force a low severity when reliable telemetry is unavailable.
- **Domain-specific rule:** If fleet controls are issued but not reliably acknowledged, trigger safety review for affected devices.

## 5. Response and communication

- **SEV-A**: Page on-call, incident commander, and duty executive; open incident bridge.
- **SEV-B**: Page primary and secondary on-call; assign incident commander.
- **SEV-C**: Notify owning team in incident channel; on-call acknowledges.
- **SEV-D**: Create tracked ticket with owning team.
- **SEV-E**: Backlog entry or preventative maintenance ticket.

The incident commander may raise or lower severity with a recorded explanation. Any downgrade requires a stabilized impact window and confirmation that overrides have cleared.

## 6. Synthetic examples

| Scenario | Observed signal | Expected classification |
|---|---|---|
| Core outage | 55% of active device command success attempts fail for 5 minutes | SEV-A |
| Major partial degradation | 22% of active attempts fail; workaround not viable | SEV-B |
| Limited issue | 6% failure in one customer segment | SEV-C (review threshold overlap) |
| Cosmetic-only problem | No impact to device command success | SEV-E |
| Integrity incident | Evidence of data corruption even with low error rate | SEV-A (override) |

## 7. Audit record

Each classification event should record: `policy_id`, `policy_version`, `incident_id`, `evaluated_at`, `severity`, `matched_rule`, `observed_metrics`, `baseline_window`, `blast_radius`, `override_used`, `confidence`, and `human_reviewer` when applicable.

## 8. Testing notes

- This document is synthetic and is **not sourced from a real company's incident handbook**.
- Example outcomes are illustrative and may need adjustment to match rule ordering and severity scale semantics.
- Test missing data, false-positive alerts, partial outages, regional rollups, fluctuating metrics, and security overrides.
