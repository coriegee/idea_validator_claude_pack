Given the validation results below, produce a judgment on the idea.

Return a JSON object with exactly these fields:

- verdict    (string)  One of: "kill", "iterate", "continue"
- confidence (number)  A value between 0.0 and 1.0 representing your certainty
- rationale  (string)  2–4 sentences explaining the verdict
- evidence   (array)   Specific data points or observations that support the verdict; minimum 2 items

Verdict definitions:
- "kill"     — the evidence clearly shows the idea is not worth pursuing further
- "iterate"  — the core need is real but the offer or audience needs adjustment
- "continue" — there is sufficient signal to move to a small live experiment

Rules:
- Use evidence, not optimism. A weak signal is not a green light.
- If evidence is ambiguous, prefer "iterate" over "continue".
- Do not recommend "continue" without at least one concrete positive signal.
- Return valid JSON only. No commentary outside the JSON object.

## Results

{results}
