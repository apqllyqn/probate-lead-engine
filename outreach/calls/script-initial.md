# Initial Call Script

**Channel:** Cold Call
**Sequence Day:** 51
**Phase:** 1 — Introduction
**Goal:** Warm call (they've received Touch 1 letter and Touch 2 postcard). Listen first, don't pitch.

---

## Pre-Call Checklist

- [ ] Confirmed number is not on National DNC or Texas No-Call lists
- [ ] Calling between 8 AM and 9 PM Central Time
- [ ] Caller ID displays accurate business number
- [ ] Have property details open: {{property_address}}, {{appraised_value}}, {{bedrooms}}/{{bathrooms}}/{{sqft}}
- [ ] Know the case type: {{case_type}}
- [ ] Know the name: {{personal_rep_first}}

---

## Opening

> "Hi, may I speak with {{personal_rep_first}}?"

**If they confirm:**

> "Hi {{personal_rep_first}}, my name is [Your Name] with [Company Name]. I sent you a letter recently about a property on {{property_address}}. I just wanted to follow up briefly — is this an okay time to talk for a minute?"

**If they say no / bad time:**

> "No problem at all. When would be a better time to call back? ... Great, I'll call you then. Have a good [morning/afternoon/evening]."

*(Note the callback time and honor it exactly.)*

**If they say yes:**

> "I appreciate that. I'll keep this short. I work with families in the area who are managing property during transitions. I reached out because I wanted to see if you had any questions about the property or if there's anything I can help with."

---

## Listen Phase

**Let them talk.** The most important part of this call is listening, not presenting. Common responses and how to handle them:

### "What do you want?"

> "That's fair — I'll get straight to the point. I help families who've inherited property figure out their options. I'm not here to pressure you into anything. I just wanted to put a voice to the letter I sent and see if you had any questions."

### "How did you get my information?"

> "Property ownership records in Harris County are public information. I work with families in these situations, so I keep an eye on the records. I understand if this feels unexpected — that's why I sent the letter first."

### "We're not interested in selling."

> "That's completely fine. Not everyone is, and there's no wrong answer. I just wanted to make sure you knew there were options available if you ever wanted to explore them. Can I leave you my number in case anything changes down the road?"

### "We're still figuring things out."

> "That makes total sense — there's no rush. These things take time. If it would help, I can share a bit about what other families in similar situations have done. Or I can just leave you my number and you can call whenever you're ready."

### "Tell me more about what you do."

> "Sure. I work with families who've inherited property and help them understand their options — whether that's selling quickly for a fair price, or even just getting advice on what the property might be worth. I handle the logistics, and I work on whatever timeline makes sense for you. There's no obligation to do anything."

---

## Information Gathering (Only If Conversation Is Going Well)

If they're engaged and willing to talk, ask these questions naturally:

1. "Have you had a chance to visit the property recently?"
2. "Is anyone currently living there or looking after it?"
3. "Do you have a sense of what you'd like to do with it long-term?"
4. "Are there other family members involved in the decision?"
5. "Is there a timeline you're working with, or is it more open-ended?"

**Do not ask about:**
- The deceased person
- Court proceedings or case details
- How they felt about the inheritance
- Their financial situation

---

## Closing

### If Interested:

> "Great — I'd love to set up a time when we can talk in more detail, maybe after you've had a chance to think about it. Would [day] work for a follow-up call? ... Perfect. I'll also send you my contact info by [mail/email/text] so you have it. Thank you for your time, {{personal_rep_first}}."

### If Not Interested:

> "I understand completely, and I appreciate you taking the time to talk. If anything ever changes, please don't hesitate to reach out. I'll leave my number with you: [Phone]. Take care."

### If Unsure / Needs Time:

> "No problem at all. There's no deadline on this. I'll leave you my number — [Phone] — and you can call anytime, even if it's months from now. I appreciate your time today."

---

## Voicemail Fallback

If the call goes to voicemail, use `script-voicemail.md` instead.

---

## Post-Call Actions

- Log the call outcome: connected / voicemail / no answer / wrong number / disconnected
- Note any information gathered
- If interested: schedule follow-up and prepare next touch
- If "do not call" requested: immediately suppress across all channels
- If wrong number: flag lead for data correction
