import json
import os
import re
from pathlib import Path
from .extractor import extract_requirements, Requirement

MATCH_SYSTEM_PROMPT = """\
You are helping annotate Web Platform Tests (WPT) with requirement IDs from a web specification.

Given a list of requirements and a list of tests (each with a name and full body), match each test \
to the requirements it likely covers. A test may cover multiple requirements. \
Not every test needs a match — if there is no good match, omit it.

For each match, provide a confidence level: "high", "medium", or "low".

Return ONLY a JSON object mapping test name to a list of matches:
{
  "test name here": [
    {"id": "section-slug:hash", "confidence": "high"},
    {"id": "section-slug:hash", "confidence": "low"}
  ],
  ...
}
"""


def _extract_tests(content: str) -> list[dict]:
    """Extract {name, body} for each promise_test in content."""
    tests = []
    pattern = re.compile(
        r'promise_test\s*\(async\s+t\s*=>\s*(\{.*?\})\s*,\s*\'(.*?)\'',
        re.DOTALL,
    )
    for m in pattern.finditer(content):
        tests.append({"name": m.group(2), "body": m.group(1).strip()})
    return tests


def _get_matches(tests: list[dict], reqs: list[Requirement]) -> dict[str, list[dict]]:
    import anthropic

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY not set. Run: export ANTHROPIC_API_KEY=your-key")

    client = anthropic.Anthropic()

    req_list = [{"id": r.id, "section": r.section, "text": r.text} for r in reqs]
    user_content = json.dumps({
        "requirements": req_list,
        "tests": tests,
    }, indent=2)

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=[{
            "type": "text",
            "text": MATCH_SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{"role": "user", "content": user_content}],
    )

    text = response.content[0].text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    return json.loads(text)


def _annotate_file(path: Path, matches: dict[str, list[dict]]) -> list[str]:
    content = path.read_text(encoding="utf-8")
    added = []

    for test_name, candidates in matches.items():
        escaped = re.escape(test_name)
        test_pattern = re.compile(
            r'([ \t]*)(promise_test\s*\(async\s+t\s*=>\s*\{.*?\},\s*\'' + escaped + r'\')',
            re.DOTALL,
        )

        m = test_pattern.search(content)
        if not m:
            continue

        indent = m.group(1)
        annotations = ""
        for candidate in candidates:
            req_id = candidate["id"]
            confidence = candidate.get("confidence", "medium")
            annotation = f"{indent}// [matched-{req_id}]  confidence:{confidence}\n"
            before = content[:m.start()]
            if f"[matched-{req_id}]" in before.split("\n")[-3:]:
                continue
            annotations += annotation
            added.append(f"  {test_name!r} → {req_id} ({confidence})")

        if annotations:
            content = content[:m.start()] + annotations + content[m.start():]

    if added:
        path.write_text(content, encoding="utf-8")

    return added


def run_match(spec_path: str, tests_dir: str) -> None:
    reqs = extract_requirements(spec_path)
    html_files = sorted(Path(tests_dir).rglob("*.html"))

    if not html_files:
        print(f"No .html files found in {tests_dir}")
        return

    for path in html_files:
        content = path.read_text(encoding="utf-8", errors="ignore")
        tests = _extract_tests(content)
        if not tests:
            continue

        print(f"\n{path.name} ({len(tests)} tests)")
        matches = _get_matches(tests, reqs)

        if not matches:
            print("  No matches found")
            continue

        added = _annotate_file(path, matches)
        for line in added:
            print(line)
