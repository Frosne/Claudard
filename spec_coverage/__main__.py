import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path
from .extractor import extract_requirements, Requirement


def file_hash(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cache_path(spec_path: str) -> Path:
    return Path(spec_path).with_suffix('.analysis.json')


def load_cache(spec_path: str) -> tuple[list[Requirement] | None, bool]:
    """Return (requirements, hash_matches). Returns (None, False) if no cache."""
    cache = cache_path(spec_path)
    if not cache.exists():
        return None, False
    with open(cache) as f:
        data = json.load(f)
    cached_hash = data.get("spec_hash")
    current_hash = file_hash(spec_path)
    reqs = [Requirement(**r) for r in data["requirements"]]
    return reqs, cached_hash == current_hash


def save_cache(spec_path: str, reqs: list[Requirement]) -> None:
    cache = cache_path(spec_path)
    with open(cache, 'w') as f:
        json.dump({
            "spec_hash": file_hash(spec_path),
            "requirements": [asdict(r) for r in reqs],
        }, f, indent=2)
    print(f"Saved analysis to {cache}")


def ask(prompt: str) -> bool:
    while True:
        answer = input(f"{prompt} (y/n): ").strip().lower()
        if answer in ('y', 'n'):
            return answer == 'y'


def cmd_extract(args):
    reqs = extract_requirements(args.spec)

    if args.analyse:
        cached, hash_matches = load_cache(args.spec)

        if cached is not None:
            if hash_matches:
                use_cache = ask("Found cached analysis for this version of the spec, use it?")
            else:
                use_cache = not ask("Spec has changed since last analysis, re-analyse?")

            if use_cache:
                reqs = cached
            else:
                from .analyser import analyse_requirements
                print("Analysing conditional requirements...", flush=True)
                reqs = analyse_requirements(reqs)
                save_cache(args.spec, reqs)
        else:
            from .analyser import analyse_requirements
            print("Analysing conditional requirements...", flush=True)
            reqs = analyse_requirements(reqs)
            save_cache(args.spec, reqs)

    if args.json:
        print(json.dumps([asdict(r) for r in reqs], indent=2))
        return

    print(f"\nFound {len(reqs)} requirements in {args.spec}\n")
    current_section = None
    for i, r in enumerate(reqs, 1):
        if r.section != current_section:
            current_section = r.section
            print(f"\n## {r.section}")
            print("-" * (len(r.section) + 3))
        print(f"\n  [{i:02d}] {r.id}")
        print(f"       {r.text}")
        for split in r.suggested_splits:
            print(f"       → Split: {split}")
        if r.maybe_incomplete:
            print(f"       ⚠ {r.incomplete_reason}")


def cmd_match(args):
    from .matcher import run_match
    run_match(args.spec, args.tests)


def cmd_status(args):
    from .status import print_status
    print_status(args.spec, args.tests)


def cmd_generate(args):
    from .generator import group_by_section, write_section_stub

    reqs = extract_requirements(args.spec)
    groups = group_by_section(reqs)

    if args.section:
        # Find matching section (case-insensitive substring match)
        matches = {s: r for s, r in groups.items() if args.section.lower() in s.lower()}
        if not matches:
            print(f"Error: no section matching '{args.section}' found.")
            print("Available sections:")
            for s in groups:
                print(f"  {s}")
            return
        groups = matches

    for section, section_reqs in groups.items():
        print(f"\n{section} ({len(section_reqs)} requirements)")
        written = write_section_stub(section, section_reqs, args.output, smart=args.smart)
        for path in written:
            print(f"  Written: {path}")


def main():
    parser = argparse.ArgumentParser(prog="spec-coverage")
    sub = parser.add_subparsers(dest="command", required=True)

    p_extract = sub.add_parser("extract", help="List normative requirements from a spec")
    p_extract.add_argument("spec", help="Path to the spec .md file")
    p_extract.add_argument("--analyse", action="store_true", help="Use AI to flag splits and incomplete clauses")
    p_extract.add_argument("--json", action="store_true", help="Output as JSON")

    p_match = sub.add_parser("match", help="Annotate test files with matched requirement IDs")
    p_match.add_argument("spec", help="Path to the spec .md file")
    p_match.add_argument("--tests", required=True, help="Directory containing test files")

    p_status = sub.add_parser("status", help="Show requirement coverage across test files")
    p_status.add_argument("spec", help="Path to the spec .md file")
    p_status.add_argument("--tests", required=True, help="Directory to scan for test files")

    p_gen = sub.add_parser("generate", help="Generate WPT test stubs from a spec")
    p_gen.add_argument("spec", help="Path to the spec .md file")
    p_gen.add_argument("--section", help="Only generate for sections matching this name")
    p_gen.add_argument("--output", default=".", help="Directory to write test files (default: current dir)")
    p_gen.add_argument("--smart", action="store_true", help="Use AI to generate specific Setup/Check comments")

    args = parser.parse_args()
    if args.command == "extract":
        cmd_extract(args)
    elif args.command == "match":
        cmd_match(args)
    elif args.command == "status":
        cmd_status(args)
    elif args.command == "generate":
        cmd_generate(args)


if __name__ == "__main__":
    main()
