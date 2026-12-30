# DeKalb County district comparison audit

Exact 2024–25 identity: NCES `1301740`, CCD `GA-644`, EDC `644`. Work started **2026-10-14 05:18:06 America/Chicago**, within the original [66-district queue](../TODO-breakout_districts.md). Original-source review passes; numerical and canonical release checks remain separate. Historical source/model approvals remain false.

## Original population and income

The [source audit](../data/source/dekalb-district-audit.json) and [replay script](../scripts/audit_dekalb.py) retain131 directory schools,129 operational and two closed. Complete unadjusted offered/enrolled grade records certify103 lower profiles, including seven charters. Coralwood (`130174000635`) is primary-only and remains outside. Operational high/mixed configurations, including the mixed Tapestry charter, remain outside; offered grades and planning counts never approve a model. Exact native ownership, full NCES identity and same-year joins are required.

Income uses each school’s own Reported CCD Final2a Direct Certification total divided by its own positive Reported Membership total, including enrolled pre-K. This individual benefits/status proxy differs from full household-income FRPL and universal meal receipt. Original Georgia definitions retain Medicaid income certification added in2024, foster records, state-funded membership and outside prekindergarten programs. Identification completeness and tested-population equivalence remain unknown. No derived count, FRPL fallback, claiming multiplier or other-year backfill is used.

Operational school membership reconciles exactly to district91752. Own school direct certification totals30607. All operational membership and direct-certification records are present. No native-only identity is joined by a name or inferred district ownership. Absence of a DeKalb-specific primary attribution note does not certify complete attribution.

## Published proficiency and remaining limits

Only original EDC v3.1 SEA-sourced Georgia Milestones EOG Regular School/All Students native G38 Levels3–4 published ProficientOrAbove_percent supplies the school rate. Direct native fractions are converted to percentages; grade percentages and count ratios never replace the published total. All103 profiles supply Math/ELA and paired Combined rates. Combined requires its own fit and externally studentized scale.

Accelerated EOG/EOC treatment remains uncertified. EDC tested and level counts may be constructed from native displays and remain unverified valid-score denominators. All valid counts, sampling variances and interval endpoints stay unavailable; enrollment/direct certification/participation never substitutes, and the ten-valid-scored floor is uncertified. Existing source holds remain without repeating failed investigations. Admissions, programs, provider roles and geometry remain unaudited.

## Independent source verification

Fifteen final focused tests, two byte-identical original builds, offline replay and compilation pass. Independent review checks96744 derived fields,103 necessary rejection cases and six controls, including fresh/current/runtime/public-repin guards. Fourteen whole original pins,2717 needed rows/82124 typed cells, full28402 rows/906008 cells and complete25685 omitted-row inventories remain auditable. Primary evidence includes24 worksheets,2143 rows and59 PDF pages; whole-state original records supply a separate cross-check.

The separate [numerical artifact](../data/source/dekalb-model-audit.json) is under independent review. No normalized contract, canonical import or public district comparison is approved at this milestone.
