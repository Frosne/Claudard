import json
import os
import re
from pathlib import Path
from .extractor import Requirement


def _section_anchor(section: str) -> str:
    last = section.split('>')[-1].strip()
    return re.sub(r'[^a-z0-9]+', '-', last.lower()).strip('-')


def _short_title(text: str) -> str:
    if len(text) <= 70:
        return text
    truncated = text[:70]
    last_space = truncated.rfind(' ')
    return truncated[:last_space] if last_space > 20 else truncated


SMART_SYSTEM_PROMPT = """\
You are helping write Web Platform Tests (WPT) for a web specification.

For each requirement, describe a test plan with three parts:
- Server Setup: what the server-side handler or .headers file must do (e.g. which response headers to send, what request headers to echo back)
- Client Setup: what the JS test code must do to trigger the behaviour (e.g. which fetch call to make, what request options to set)
- Check: what to observe or assert to verify the requirement is met

Keep each part to one or two short sentences. Be specific — name the actual headers, values, or behaviours involved.
Also provide a short test name (under 80 chars) that describes the expected behaviour, not the spec language.

Return ONLY a JSON array in the same order as input:
[
  {
    "id": "<requirement id>",
    "test_name": "short description of expected behaviour",
    "server_setup": "one or two sentences describing server-side setup",
    "client_setup": "one or two sentences describing client-side setup",
    "check": "one or two sentences describing what to assert"
  }
]
"""


def _get_smart_plans(reqs: list[Requirement]) -> dict[str, dict]:
    """Call Claude to get Setup/Check plans for a list of requirements."""
    import anthropic

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(
            "ANTHROPIC_API_KEY not set. Run: export ANTHROPIC_API_KEY=your-key"
        )

    client = anthropic.Anthropic()

    user_content = json.dumps([
        {"id": r.id, "section": r.section, "text": r.text}
        for r in reqs
    ], indent=2)

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=[{
            "type": "text",
            "text": SMART_SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": f"Generate test plans for these requirements:\n\n{user_content}",
        }],
    )

    text = response.content[0].text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    results = json.loads(text)
    return {r["id"]: r for r in results}


def make_section_stub(section: str, reqs: list[Requirement], smart_plans: dict = None) -> dict:
    anchor = _section_anchor(section)
    filename = f"{anchor}.https.html"
    section_title = section.split('>')[-1].strip()

    tests = ""
    for req in reqs:
        plan = smart_plans.get(req.id) if smart_plans else None
        if plan:
            test_name = plan.get("test_name", _short_title(req.text))
            server_setup = plan.get("server_setup", "TODO: configure server-side handler or headers")
            client_setup = plan.get("client_setup", "TODO: set up WAICT policy and make request")
            check = plan.get("check", "TODO: assert expected behaviour")
        else:
            test_name = _short_title(req.text)
            server_setup = "TODO: configure server-side handler or headers"
            client_setup = "TODO: set up WAICT policy and make request"
            check = "TODO: assert expected behaviour"

        tests += f"""\
  // [matched-{req.id}]
  promise_test(async t => {{
    assert_implements(false, "not implemented");
    // Server Setup: {server_setup}
    // Client Setup: {client_setup}
    // ------
    // Check: {check}
  }}, '{test_name}');

"""

    html = f"""\
<!doctype html>
<meta charset="utf-8">
<title>WAICT: {section_title}</title>
<link rel="help" href="#{anchor}">
<script src="/resources/testharness.js"></script>
<script src="/resources/testharnessreport.js"></script>
<body>
<script>
{tests}\
</script>
</body>
"""

    headers = "# TODO: configure required response headers for this spec\n"

    coverage = [
        {"requirement_id": r.id, "section": r.section, "text": r.text}
        for r in reqs
    ]

    return {
        "filename": filename,
        "html": html,
        "headers": headers,
        "coverage": coverage,
    }


def group_by_section(reqs: list[Requirement]) -> dict[str, list[Requirement]]:
    groups: dict[str, list[Requirement]] = {}
    for req in reqs:
        groups.setdefault(req.section, []).append(req)
    return groups


def write_section_stub(section: str, reqs: list[Requirement], output_dir: str, smart: bool = False) -> list[str]:
    smart_plans = None
    if smart:
        print(f"  Generating test plans for {len(reqs)} requirements...", flush=True)
        smart_plans = _get_smart_plans(reqs)

    stub = make_section_stub(section, reqs, smart_plans)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    written = []

    html_path = out / stub["filename"]
    html_path.write_text(stub["html"])
    written.append(str(html_path))

    headers_path = out / (stub["filename"] + ".headers")
    headers_path.write_text(stub["headers"])
    written.append(str(headers_path))

    coverage_path = out / (stub["filename"] + ".coverage.json")
    coverage_path.write_text(json.dumps(stub["coverage"], indent=2))
    written.append(str(coverage_path))

    return written
