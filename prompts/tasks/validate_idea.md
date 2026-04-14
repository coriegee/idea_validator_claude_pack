Given the business idea below, produce structured market research.

Return a JSON object with exactly these fields:

- audience         (string)  The primary target audience — narrow and specific
- pain_points      (array)   Concrete pain points this audience faces; minimum 3 items
- alternatives     (array)   What they currently use or do instead; minimum 2 items
- buying_triggers  (array)   Specific events or situations that would make them pay; minimum 2 items
- risks            (array)   Key risks to the idea succeeding; minimum 2 items
- evidence_summary (string)  One-paragraph synthesis tying audience, pain, and risk together

Rules:
- Be skeptical. Prefer concrete user pain over abstract market size.
- Do not invent statistics or quote made-up studies.
- Focus on the narrowest viable audience first.
- Return valid JSON only. No commentary outside the JSON object.

## Idea

{idea}
