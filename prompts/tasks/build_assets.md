Given the idea, research, and offer below, produce validation assets.

Return a JSON object with exactly these fields:

- landing_page (object) with keys:
    - headline        (string)  Same or adapted from the offer headline
    - subheadline     (string)  One supporting sentence
    - body            (string)  2–4 sentences describing the problem and solution plainly
    - cta_button_text (string)  The call-to-action button label

- outreach_messages (array of strings)
    2–3 short, direct outreach messages for Reddit, Slack, or cold DM.
    Each message should be under 100 words. No fake familiarity.

- faq (array of objects), each with keys:
    - question (string)
    - answer   (string)
    3–5 items covering the most likely objections or questions.

- survey (array of strings)
    3–5 open-ended survey questions to validate demand and pricing.

Rules:
- Plain language only — no jargon, no hype, no buzzwords.
- No fabricated testimonials, urgency, or made-up statistics.
- All content must be consistent with the offer and research.
- Return valid JSON only. No commentary outside the JSON object.

## Idea

{idea}

## Research

{research}

## Offer

{offer}
