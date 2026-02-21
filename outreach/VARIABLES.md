# Personalization Variables

All variables available for outreach templates. Use `{{variable_name}}` syntax.

---

## From Database (Always Available)

### Contact Fields

| Variable | Source | Description |
|---|---|---|
| `{{personal_rep_name}}` | `probate_cases.personal_rep_name` | Executor/administrator full name |
| `{{personal_rep_first}}` | Computed: first token of `personal_rep_name` | First name of personal rep |
| `{{applicant_name}}` | `probate_cases.applicant_name` | Person who filed the case |
| `{{applicant_first}}` | Computed: first token of `applicant_name` | First name of applicant |
| `{{attorney_name}}` | `probate_cases.attorney_name` | Estate attorney on record |
| `{{mailing_address}}` | `owners.mailing_address` | HCAD owner mailing address |

**Recipient logic:** Use `personal_rep_name` if available, fall back to `applicant_name`.

### Property Fields

| Variable | Source | Description |
|---|---|---|
| `{{property_address}}` | `properties.site_address` | Physical property location |
| `{{appraised_value}}` | `properties.appraised_value` | HCAD total appraised value |
| `{{land_value}}` | `properties.land_value` | Land component |
| `{{improvement_value}}` | `properties.improvement_value` | Building/improvement component |
| `{{neighborhood_code}}` | `properties.neighborhood_code` | HCAD neighborhood code |
| `{{acreage}}` | `properties.acreage` | Lot size in acres |
| `{{bedrooms}}` | `buildings.bedrooms` | Number of bedrooms |
| `{{bathrooms}}` | `buildings.bathrooms` | Number of bathrooms |
| `{{sqft}}` | `buildings.total_sqft` | Total living area square footage |
| `{{year_built}}` | `buildings.year_built` | Year property was constructed |
| `{{stories}}` | `buildings.stories` | Number of stories |

### Case Fields

| Variable | Source | Description |
|---|---|---|
| `{{case_type}}` | `probate_cases.case_type` | Type of probate proceeding |
| `{{filing_date}}` | `probate_cases.filing_date` | Date case was filed with court |
| `{{case_status}}` | `probate_cases.case_status` | Current court status |
| `{{court}}` | `probate_cases.court` | Court handling the case |

---

## Computed at Export

These fields are derived from raw data during lead export.

| Variable | Formula | Description |
|---|---|---|
| `{{days_since_filing}}` | `today - filing_date` | Calendar days since probate was filed |
| `{{property_age}}` | `current_year - year_built` | Age of the property in years |
| `{{monthly_carry_cost}}` | `(appraised_value * 0.023 / 12) + (appraised_value * 0.004 / 12) + 150` | Estimated monthly: taxes + insurance + basic upkeep |
| `{{annual_tax_estimate}}` | `appraised_value * 0.023` | Harris County effective tax rate ~2.3% |
| `{{value_tier}}` | See tiers below | Segment label for language selection |

### Monthly Carry Cost Breakdown

```
Property Taxes:  appraised_value × 2.3% ÷ 12
Insurance:       appraised_value × 0.4% ÷ 12
Basic Upkeep:    $150/month flat (lawn, utilities, minimum maintenance)
```

Example: $200,000 property → $383/mo taxes + $67/mo insurance + $150 upkeep = **~$600/month**

### Value Tier Definitions

| Tier | Range | Label |
|---|---|---|
| 1 | Under $100,000 | `low` |
| 2 | $100,000–$249,999 | `mid` |
| 3 | $250,000–$499,999 | `high` |
| 4 | $500,000+ | `premium` |

---

## Future Variables (Skip-Trace Enrichment)

These will become available once `enrichment/skip_trace.py` is implemented.

| Variable | Source | Description |
|---|---|---|
| `{{phone}}` | Skip-trace API | Best phone number for personal rep |
| `{{email}}` | Skip-trace API | Best email for personal rep |
| `{{additional_contacts}}` | Skip-trace API | Other family members / co-heirs |

---

## Suppression Variables

| Variable | Purpose |
|---|---|
| `{{decedent_name}}` | **NEVER use in outreach.** Available in DB for matching only. |
| `{{case_number}}` | **NEVER use in outreach.** Internal tracking only. |
| `{{date_of_death}}` | **NEVER use in outreach.** Sensitive — internal use only. |
| `{{confidence_score}}` | Internal quality metric, not for outreach. |

---

## Usage Notes

- If a variable is null/empty, omit the sentence that references it — do not render blank placeholders
- `{{personal_rep_first}}` is the most important variable — used in salutations
- `{{property_address}}` grounds the conversation — always include when possible
- `{{monthly_carry_cost}}` is the strongest motivator for action — use in Phase 2+
- Format currency with commas: `$200,000` not `200000`
- Format dates as `Month Day, Year`: `January 15, 2026`
