# Master Outreach Sequence

14-touch sequence across 365 days, then quarterly nurture. All timing starts from `{{filing_date}}`.

---

## Timing Rules

1. **Nothing before Day 30** — mandatory grieving period after filing
2. **14-day minimum** between same-channel mail touches
3. **30-day minimum** between phone calls
4. **Immediate suppression** on any "stop", "do not contact", or "not interested" response
5. **Tax-delinquent acceleration** — subtract 15 days from Phase 2+ timing
6. **Skip email/SMS/call** if skip-trace data is unavailable — mail-only fallback
7. **Attorney track runs in parallel** — independent of heir/executor sequence

---

## Phase 1: Introduction (Days 30–60)

First contact. Empathy-forward, no business pitch in the first touch. Goal: establish that you exist and you're not a predator.

| Touch | Day | Channel | File | Angle |
|---|---|---|---|---|
| 1 | 30 | Letter | `letters/touch01-intro.md` | Empathy intro, acknowledge difficulty, soft offer to help |
| 2 | 44 | Postcard | `postcards/touch02-postcard.md` | Brief follow-up, "thinking of you" |
| 3 | 51 | Phone | `calls/script-initial.md` | Warm call referencing letter, listen-first |

**Phase 1 goal:** Name recognition. They've seen your name twice in mail before you call.

---

## Phase 2: Education (Days 60–120)

Now that they've seen your name, shift to providing useful information about the costs and logistics of holding inherited property.

| Touch | Day | Channel | File | Angle |
|---|---|---|---|---|
| 4 | 60 | Letter | `letters/touch04-carrying-costs.md` | Monthly cost of holding vacant property |
| 5 | 90 | Postcard | `postcards/touch05-social-proof.md` | Testimonial from past client |
| 6 | 100 | Voicemail | `calls/script-voicemail.md` | 25-second voicemail drop |
| 7 | 105 | Email | `emails/email01-intro.md` | Soft digital intro (if email available) |

**Phase 2 goal:** Education. They understand the cost of inaction.

---

## Phase 3: Nurture (Days 120–195)

Longer intervals. Mix of problem-solving angles and ongoing presence.

| Touch | Day | Channel | File | Angle |
|---|---|---|---|---|
| 8 | 120 | Letter | `letters/touch08-problem-solving.md` | We handle messy situations |
| 9 | 150 | Postcard | `postcards/touch09-nurture.md` | Quarterly check-in |
| 10 | 165 | Email | `emails/email02-followup.md` | Carrying cost angle via email |
| 11 | 180 | Letter | `letters/touch11-tax-urgency.md` | Tax accumulation warning |
| 12 | 195 | SMS | `sms/sms01-check-in.md` | One-and-done text (if phone available) |

**Phase 3 goal:** Stay present without being aggressive. Catch them when they're ready.

---

## Phase 4: Re-Engagement (Day 365+)

One year since filing. Probate may be wrapping up or stalled. Final structured touches before moving to evergreen nurture.

| Touch | Day | Channel | File | Angle |
|---|---|---|---|---|
| 13 | 365 | Letter | `letters/touch13-reengagement.md` | "Still thinking about it?" |
| 14 | 380 | Phone | `calls/script-followup.md` | Second call attempt |

**Phase 4 goal:** Catch people whose probate just closed or who are now motivated.

---

## Quarterly Nurture (Day 450+)

After the 14-touch sequence, move to quarterly postcard nurture indefinitely until:
- They respond (positive or negative)
- Property transfers out of estate
- 3 years pass since filing (remove from active list)

Use `postcards/touch09-nurture.md` as the template with rotating angles.

---

## Attorney Track (Parallel)

Runs independently from the heir/executor sequence. Targets the attorney of record.

| Touch | Day | Channel | File |
|---|---|---|---|
| A1 | 35 | Letter | `attorney/attorney-intro.md` |
| A2 | 65 | Letter | `attorney/attorney-followup.md` |

**Attorney goal:** Referral source. Attorneys manage dozens of estates and can send ongoing deal flow.

---

## Tax-Delinquent Acceleration

If the property has delinquent taxes (from `enrichment/tax_delinquency.py`), compress the timeline:

| Phase | Standard | Accelerated | Reduction |
|---|---|---|---|
| Phase 1 | Days 30–60 | Days 30–60 | No change (still respect grieving) |
| Phase 2 | Days 60–120 | Days 45–105 | -15 days |
| Phase 3 | Days 120–195 | Days 105–180 | -15 days |
| Phase 4 | Day 365 | Day 300 | -65 days |

Rationale: tax-delinquent properties have real deadlines (tax sale). Earlier contact is genuinely helpful.

---

## Sequence State Tracking

Each lead should carry these status values:

| Status | Meaning |
|---|---|
| `new` | Matched but not yet in sequence |
| `sequenced` | Active in outreach sequence |
| `responded` | Any response received — pause sequence, move to manual |
| `meeting_set` | Appointment scheduled |
| `contracted` | Under contract |
| `closed` | Deal completed |
| `suppressed` | Do-not-contact requested |
| `expired` | 3+ years since filing, no response |

---

## Visual Timeline

```
Day:  30    44    51    60    90   100   105   120   150   165   180   195       365   380
      |     |     |     |     |     |     |     |     |     |     |     |         |     |
      L1    P2    C3    L4    P5    VM6   E7    L8    P9    E10   L11   S12       L13   C14
      ├─ Phase 1 ─┤    ├──── Phase 2 ────────┤ ├──── Phase 3 ─────────────┤      ├─P4─┤

L = Letter  P = Postcard  C = Call  VM = Voicemail  E = Email  S = SMS
```
