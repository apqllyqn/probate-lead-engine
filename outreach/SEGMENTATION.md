# Lead Segmentation Guide

How to segment probate leads for content personalization. Each dimension affects language, timing, or channel selection.

---

## Dimension 1: Case Type

The `{{case_type}}` field from probate filings determines the heir's legal situation and drives content variants.

### Independent Administration

**Who:** Executor named in will with full authority to sell without court approval.
**Content angle:** Straightforward, action-oriented. Emphasize simplicity: "You have the authority to make this decision on your own timeline."
**Timing:** Standard sequence. These are your best conversion candidates.
**Estimated share:** ~40% of filings.

### Muniment of Title

**Who:** Will is admitted to prove title, but no formal administration needed. Typically no debts.
**Content angle:** Speed. "The property title can transfer quickly — we can work on your timeline."
**Timing:** Accelerate Phase 2 by 10 days. These resolve fast and leads go cold quickly.
**Estimated share:** ~20% of filings.

### Dependent Administration

**Who:** Court supervises every transaction. Executor needs court approval to sell.
**Content angle:** Patience, process awareness. "We understand there are court steps involved — we've worked with that process before."
**Timing:** Extend Phase 2–3 by 30 days. Court calendar adds delays.
**Estimated share:** ~15% of filings.

### Heirship

**Who:** No will. Court determines heirs. Often multiple parties with competing interests.
**Content angle:** Long-game relationship building. "When multiple family members are involved, it can help to have options on the table."
**Timing:** Double Phase 3 nurture interval. These cases take 12–24 months.
**Estimated share:** ~15% of filings.

### Small Estate Affidavit

**Who:** Estate under $75,000, simplified process.
**Content angle:** Casual, low-pressure, quick resolution. "A straightforward situation with a simple solution."
**Timing:** Standard or slightly accelerated. Low-value = less deliberation.
**Estimated share:** ~10% of filings.

---

## Dimension 2: Property Value Tier

The `{{appraised_value}}` field determines language sophistication and offer framing.

### Tier 1: Under $100,000

**Language:** Direct, simple. "As-is, no repairs needed."
**Emphasis:** Convenience, speed, no hassle.
**Typical property:** Older home, smaller lot, may need significant work.
**Letter style:** Shorter, more casual.

### Tier 2: $100,000–$249,999

**Language:** Balanced. Professional but approachable.
**Emphasis:** Fair pricing, flexible terms, smooth process.
**Typical property:** Median Houston-area home.
**Letter style:** Standard templates work well here.

### Tier 3: $250,000–$499,999

**Language:** More sophisticated. "Fair market evaluation" not "cash offer."
**Emphasis:** Professionalism, market knowledge, fair pricing.
**Typical property:** Nicer neighborhoods, well-maintained.
**Letter style:** Longer, more detailed, emphasize credentials.

### Tier 4: $500,000+

**Language:** Consultative. "We'd like to discuss options for the property."
**Emphasis:** Soft touch, no pressure, longer relationship building.
**Typical property:** High-end Houston neighborhoods.
**Letter style:** Formal, estate-planning tone. Consider attorney outreach first.
**Timing:** Extend all phases by 30 days. High-value = high deliberation.

---

## Dimension 3: Time Since Filing

The `{{days_since_filing}}` computed field determines urgency and appropriate language.

| Range | Label | Behavior |
|---|---|---|
| 0–29 days | **Too Early** | Do not contact. Mandatory hold. |
| 30–90 days | **Fresh** | Empathy-first. No business language. Phases 1–2. |
| 91–180 days | **Active** | Can introduce cost-of-holding angles. Phases 2–3. |
| 181–365 days | **Seasoned** | Direct about solutions. They've had time to process. Phase 3–4. |
| 366+ days | **Aged** | Re-engagement. "Still dealing with the property?" Phase 4. |

### Late-Entry Leads

If a lead enters the system when `days_since_filing > 90`, skip Phase 1 (intro already feels stale) and enter at the appropriate phase:
- 91–180 days → Start at Touch 4 (carrying costs letter)
- 181–365 days → Start at Touch 8 (problem-solving letter)
- 366+ days → Start at Touch 13 (re-engagement letter)

---

## Dimension 4: Tax Status

If tax delinquency enrichment is available, segment by tax standing.

| Status | Behavior |
|---|---|
| **Current** | Standard sequence |
| **1 year delinquent** | Accelerate Phase 2+ by 15 days. Add tax angle to letters. |
| **2+ years delinquent** | Accelerate by 30 days. Tax urgency becomes primary angle. |
| **Tax sale pending** | Immediate priority. Skip to Phase 2 after grieving period. |

---

## Dimension 5: Property Condition Signals

Inferred from HCAD data — not direct condition inspections, but useful proxies.

| Signal | Indicator | Content Adjustment |
|---|---|---|
| **Old construction** | `year_built < 1970` | Emphasize "as-is, no repairs" angle |
| **High land-to-improvement ratio** | `land_value > improvement_value` | Property value is in the land, not the building |
| **Low improvement value** | `improvement_value < $30,000` | Building may be teardown — emphasize lot value |
| **Large lot** | `acreage > 0.5` | Mention development potential in higher tiers |

---

## Segment Matrix (Primary)

For production, segment each lead into a primary bucket using this priority:

```
1. Case Type (determines legal messaging)
2. Value Tier (determines language sophistication)
3. Tax Status (determines timing acceleration)
4. Time Since Filing (determines entry point)
```

Example segments:
- `independent_admin / mid / current / fresh` → Standard sequence, standard language
- `heirship / high / current / fresh` → Extended nurture, sophisticated language
- `muniment / low / delinquent_1yr / active` → Accelerated, direct language, tax angle
- `dependent_admin / premium / current / seasoned` → Extended, formal, patience-focused

---

## Implementation Notes

- Store the segment assignment on the lead record at export time
- Each content file includes variant sections marked with `<!-- VARIANT: case_type -->` headers
- At send time, select the variant matching the lead's primary case type
- Value tier adjustments are language tweaks within each variant, not separate templates
- If case type is unknown or unusual, default to Independent Administration language
