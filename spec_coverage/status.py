import re
from pathlib import Path
from .extractor import extract_requirements, Requirement

CONFIRMED_RE = re.compile(r'//\s+\[([a-z0-9\-]+:[a-f0-9]{8})\](?!\s*confidence)')
SUGGESTED_RE = re.compile(r'//\s+\[matched-([a-z0-9\-]+:[a-f0-9]{8})\]')


def scan_test_files(tests_dir: str) -> tuple[set[str], set[str], dict[str, list[str]]]:
    """Return (confirmed_ids, suggested_ids, all_ids_to_files)."""
    confirmed = set()
    suggested = set()
    found: dict[str, list[str]] = {}

    for path in Path(tests_dir).rglob("*.html"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for req_id in CONFIRMED_RE.findall(text):
            confirmed.add(req_id)
            found.setdefault(req_id, []).append(path.name)
        for req_id in SUGGESTED_RE.findall(text):
            suggested.add(req_id)
            found.setdefault(req_id, []).append(path.name)

    return confirmed, suggested, found


def print_status(spec_path: str, tests_dir: str) -> None:
    reqs = extract_requirements(spec_path)
    confirmed, suggested, found = scan_test_files(tests_dir)

    current_req_ids = {r.id for r in reqs}
    stale_ids = {req_id: files for req_id, files in found.items() if req_id not in current_req_ids}

    current_section = None
    n_confirmed = 0
    n_suggested = 0

    for req in reqs:
        if req.section != current_section:
            current_section = req.section
            print(f"\n## {req.section}")

        if req.id in confirmed:
            status = "✓"
            n_confirmed += 1
        elif req.id in suggested:
            status = "?"
            n_suggested += 1
        else:
            status = "✗"

        print(f"  [{status}] {req.id}")
        print(f"       {req.text[:100]}{'...' if len(req.text) > 100 else ''}")

    total = len(reqs)
    n_missing = total - n_confirmed

    if stale_ids:
        print(f"\n## Stale annotations (requirement no longer in spec)")
        for req_id, files in sorted(stale_ids.items()):
            print(f"  [!] {req_id}")
            for f in files:
                print(f"       {f}")

    print(f"\n{'─' * 50}")
    print(f"  ✓ Covered:   {n_confirmed}/{total}")
    print(f"  ? Suggested: {n_suggested}/{total}")
    print(f"  ✗ Missing:   {n_missing}/{total}")
    if stale_ids:
        print(f"  ! Stale:     {len(stale_ids)}")
