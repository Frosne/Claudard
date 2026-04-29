import json
import os
import anthropic
from .extractor import Requirement

SYSTEM_PROMPT = """\
You analyse normative requirements from web specifications.

For each requirement you receive, determine:

1. **suggested_splits**: If the requirement has multiple independent conditions \
(e.g. "when A or when B, MUST do C"), provide a list of split versions — one per condition. \
Each split should be a complete, standalone requirement sentence. \
If no split is needed, return an empty list.

2. **maybe_incomplete**: True if the requirement is conditional ("When X..." or "If X...") \
but the spec does not say what happens when the condition does NOT hold. \
False if the requirement is unconditional, or if the negative case is clearly implied \
(e.g. a MUST NOT that covers the negative implicitly).

3. **incomplete_reason**: If maybe_incomplete is true, a short sentence describing \
what case is unspecified (e.g. "negative case unspecified: what should happen when \
neither condition holds?"). Empty string otherwise.

Return ONLY a JSON array, one object per requirement, in the same order as input:
[
  {
    "id": "<requirement id>",
    "suggested_splits": ["...", "..."],
    "maybe_incomplete": true,
    "incomplete_reason": "..."
  }
]
"""


def analyse_requirements(reqs: list[Requirement]) -> list[Requirement]:
    # Only analyse conditional requirements — they're the interesting ones
    conditional = [r for r in reqs if r.text.strip().startswith(('When ', 'If ', 'In '))]

    if not conditional:
        return reqs

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set.")
        print("Set it with: export ANTHROPIC_API_KEY=your-key")
        return reqs

    client = anthropic.Anthropic()

    user_content = json.dumps([
        {"id": r.id, "text": r.text}
        for r in conditional
    ], indent=2)

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=[{
            "type": "text",
            "text": SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": f"Analyse these requirements:\n\n{user_content}"
        }],
    )

    text = response.content[0].text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    results = json.loads(text)
    results_by_id = {r["id"]: r for r in results}

    for req in reqs:
        if req.id in results_by_id:
            result = results_by_id[req.id]
            req.suggested_splits = result.get("suggested_splits", [])
            req.maybe_incomplete = result.get("maybe_incomplete", False)
            req.incomplete_reason = result.get("incomplete_reason", "")

    return reqs
