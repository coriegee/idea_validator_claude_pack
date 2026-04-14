Given the business idea and research below, produce one narrow, testable offer.

Return a JSON object with exactly these fields:

- audience_segment    (string)   The specific sub-group being targeted
- pain_point          (string)   The single pain point this offer addresses
- offer_type          (string)   e.g. "1:1 consultation", "template pack", "workshop", "done-for-you service"
- headline            (string)   A clear, benefit-focused headline (max 12 words)
- subheadline         (string)   Optional supporting sentence; omit or set null if not needed
- cta                 (string)   The call-to-action button or link text (max 6 words)
- price_gbp           (integer)  Price in GBP, or null if not yet determined
- manual_delivery_plan (string)  How you would deliver this manually in the next 72 hours, step by step

Rules:
- One audience segment, one pain point, one CTA — no compound offers.
- Prefer manually deliverable formats that require no build time.
- No hype, no fake urgency, no fabricated social proof.
- Return valid JSON only. No commentary outside the JSON object.

## Idea

{idea}

## Research

{research}
