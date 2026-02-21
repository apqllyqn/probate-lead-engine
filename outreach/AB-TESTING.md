# A/B Testing Framework

Systematic testing plan for optimizing outreach performance across all channels.

---

## Testing Principles

1. **Test one variable at a time** — Isolate the element being tested
2. **Minimum sample size: 100 per variant** — Smaller samples produce noise, not signal
3. **Run for a full send cycle** — Don't cut tests short based on early results
4. **Track by channel** — Mail, email, call, and SMS have different success metrics
5. **Document every test** — Record hypothesis, variants, sample size, dates, and results

---

## Direct Mail Tests

### Test 1: Envelope Style

**Hypothesis:** Handwritten-look envelopes outperform printed envelopes.

| Variant | Description |
|---|---|
| A (Control) | Standard printed envelope, company return address |
| B | Hand-addressed look (handwriting font), first-name-only return address |

**Metric:** Response rate (calls + texts + returned mail with note)
**Sample:** First 200 Touch 1 letters, split evenly
**Run time:** 60 days from first send

### Test 2: Letter Length

**Hypothesis:** Shorter letters (under 150 words) outperform longer letters for Touch 1.

| Variant | Description |
|---|---|
| A (Control) | Full `touch01-intro.md` (~250 words) |
| B | Trimmed version (~120 words), same core message |

**Metric:** Response rate
**Sample:** 200 leads, split evenly
**Run time:** 60 days

### Test 3: Letter vs. Postcard for Touch 2

**Hypothesis:** A second letter outperforms a postcard for Touch 2.

| Variant | Description |
|---|---|
| A (Control) | Postcard (`touch02-postcard.md`) |
| B | Short letter in envelope |

**Metric:** Cumulative response rate through Touch 3
**Sample:** 200 leads, split evenly

### Test 4: Carrying Cost Specificity

**Hypothesis:** Including the specific `{{monthly_carry_cost}}` number outperforms a vague "costs add up" statement.

| Variant | Description |
|---|---|
| A (Control) | Specific: "That property could be costing around ${{monthly_carry_cost}} every month" |
| B | Vague: "The ongoing costs of maintaining an unoccupied property can be significant" |

**Metric:** Response rate on Touch 4 letter
**Sample:** 200 leads, split evenly

---

## Email Tests

### Test 5: Subject Line

**Hypothesis:** Property-address subject lines outperform generic subject lines.

| Variant | Description |
|---|---|
| A (Control) | "A question about {{property_address}}" |
| B | "Can I help with something?" |
| C | "{{personal_rep_first}}, quick question" |

**Metric:** Open rate, then reply rate
**Sample:** 150 leads (50 per variant)

### Test 6: Email Length

**Hypothesis:** Ultra-short emails (3–4 sentences) outperform longer educational emails.

| Variant | Description |
|---|---|
| A (Control) | Full `email01-intro.md` |
| B | 3-sentence version: empathy + offer + CTA |

**Metric:** Reply rate
**Sample:** 100 leads, split evenly

---

## Call Tests

### Test 7: Opening Line

**Hypothesis:** Referencing the letter ("I sent you a letter recently") outperforms a cold open.

| Variant | Description |
|---|---|
| A (Control) | "I recently sent you a letter about a property on {{property_address}}" |
| B | "I work with families in the area who have inherited property" |

**Metric:** Conversation length (seconds past intro), appointment set rate
**Sample:** 100 calls, split evenly

### Test 8: Voicemail Length

**Hypothesis:** 15-second voicemails outperform 25-second voicemails.

| Variant | Description |
|---|---|
| A (Control) | Full `script-voicemail.md` (~25 seconds) |
| B | Trimmed to name + property address + callback number only (~15 seconds) |

**Metric:** Callback rate
**Sample:** 100 voicemails, split evenly

---

## Sequence Tests

### Test 9: Timing Compression

**Hypothesis:** Compressing Phase 2 timing by 15 days increases overall response rate without increasing complaints.

| Variant | Description |
|---|---|
| A (Control) | Standard timing per `SEQUENCE.md` |
| B | Phase 2 starts Day 45 instead of Day 60 |

**Metric:** Response rate through Phase 2, complaint rate
**Sample:** 200 leads, split evenly
**Run time:** 120 days

### Test 10: Channel Sequence

**Hypothesis:** Leading with a call (Day 35) before the first letter decreases response rate. (Confirming mail-first is correct.)

| Variant | Description |
|---|---|
| A (Control) | Letter first (Day 30), call second (Day 51) |
| B | Call first (Day 35), letter second (Day 44) |

**Metric:** Response rate, complaint rate
**Sample:** 200 leads, split evenly

---

## Tracking Setup

### Required Fields per Touch

| Field | Purpose |
|---|---|
| `lead_id` | Links to lead record |
| `touch_number` | Which sequence touch (1–14) |
| `variant` | A, B, or C |
| `sent_date` | When the touch was sent |
| `channel` | mail, email, call, sms |
| `response_received` | Boolean |
| `response_date` | When response came in |
| `response_type` | call_inbound, text_inbound, email_reply, mail_reply, voicemail_callback |
| `response_sentiment` | positive, neutral, negative, stop_request |
| `appointment_set` | Boolean |
| `deal_closed` | Boolean |

### Minimum Metrics to Track

| Channel | Primary Metric | Secondary Metric |
|---|---|---|
| Mail | Response rate | Cost per response |
| Email | Reply rate | Open rate |
| Call | Conversation rate (>30s) | Appointment set rate |
| Voicemail | Callback rate | — |
| SMS | Reply rate | Opt-out rate |

---

## Test Calendar

Run tests in sequence, not in parallel, to avoid confounding results.

| Month | Test | Channel |
|---|---|---|
| 1 | Test 1: Envelope style | Mail |
| 2 | Test 5: Subject line | Email |
| 3 | Test 4: Carrying cost specificity | Mail |
| 4 | Test 7: Opening line | Call |
| 5 | Test 9: Timing compression | Sequence |
| 6 | Review all results, update templates |

After Month 6, begin testing value-tier-specific variants and case-type-specific language.
