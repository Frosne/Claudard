import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

NORMATIVE_RE = re.compile(r'\b(MUST NOT|MUST|SHALL NOT|SHALL|SHOULD NOT|SHOULD|MAY NOT|MAY)\b')


@dataclass
class Requirement:
    id: str
    section: str
    text: str
    context: str = ""
    suggested_splits: list[str] = field(default_factory=list)
    maybe_incomplete: bool = False
    incomplete_reason: str = ""


def slugify(text: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def make_id(section_slug: str, text: str) -> str:
    h = hashlib.sha256(text.encode()).hexdigest()[:8]
    return f"{section_slug}:{h}"


def strip_markdown(text: str) -> str:
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)  # [text](url) -> text
    text = re.sub(r'`([^`]+)`', r'\1', text)              # `code` -> code
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)        # **bold** -> bold
    text = re.sub(r'\*([^*]+)\*', r'\1', text)             # *italic* -> italic
    return text.strip()


def split_sentences(text: str) -> list[str]:
    # Protect abbreviations before splitting
    text = text.replace('e.g.,', 'EGCOMMA').replace('i.e.,', 'IECOMMA')
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z\(])', text)
    return [p.replace('EGCOMMA', 'e.g.,').replace('IECOMMA', 'i.e.,') for p in parts]


def extract_requirements(spec_path: str) -> list[Requirement]:
    content = Path(spec_path).read_text(encoding='utf-8')
    lines = content.split('\n')

    requirements = []
    section_stack: list[tuple[int, str, str]] = []  # (level, title, slug)
    in_code_block = False
    paragraph_lines: list[str] = []
    # Stack of (indent_level, prefix_text) for nested list headers.
    # indent_level -1 means the prefix came from a paragraph (applies to all indents).
    prefix_stack: list[tuple[int, str]] = []

    def section_path() -> str:
        return ' > '.join(title for _, title, _ in section_stack)

    def section_slug() -> str:
        return '--'.join(slug for _, _, slug in section_stack) or 'intro'

    def add_req(text: str, context: str = "") -> None:
        clean = strip_markdown(re.sub(r'\s+', ' ', text).strip())
        if not NORMATIVE_RE.search(clean):
            return
        requirements.append(Requirement(
            id=make_id(section_slug(), clean),
            section=section_path(),
            text=clean,
            context=context,
        ))

    def flush_paragraph() -> None:
        if not paragraph_lines:
            return
        para = ' '.join(paragraph_lines)
        context = strip_markdown(re.sub(r'\s+', ' ', para).strip())
        # If the paragraph ends with ':', it's a list header — push as root prefix
        if context.endswith(':') and NORMATIVE_RE.search(context):
            prefix_stack.clear()
            prefix_stack.append((-1, context))
        else:
            prefix_stack.clear()
            if NORMATIVE_RE.search(para):
                for sentence in split_sentences(para):
                    if NORMATIVE_RE.search(sentence):
                        add_req(sentence, context=context)
        paragraph_lines.clear()

    for line in lines:
        if line.startswith('```'):
            flush_paragraph()
            in_code_block = not in_code_block
            continue

        if in_code_block:
            continue

        # Skip blockquotes and editorial notes
        if line.startswith('>'):
            flush_paragraph()
            continue

        # Headings
        m = re.match(r'^(#{1,4})\s+(.+)', line)
        if m:
            flush_paragraph()
            prefix_stack.clear()
            level = len(m.group(1))
            title = m.group(2).strip()
            while section_stack and section_stack[-1][0] >= level:
                section_stack.pop()
            section_stack.append((level, title, slugify(title)))
            continue

        if not line.strip():
            # Blank line only clears list_prefix if not immediately before a list
            flush_paragraph()
            continue

        # List items
        list_m = re.match(r'^\s*[\*\-]\s+(.+)', line)
        num_m = re.match(r'^\s*\d+\.\s+(.+)', line)
        if list_m or num_m:
            flush_paragraph()
            indent = len(line) - len(line.lstrip())
            item = (list_m or num_m).group(1)

            # Pop stack entries that are at the same or deeper indent than current line
            while prefix_stack and prefix_stack[-1][0] >= indent:
                prefix_stack.pop()

            prefix = prefix_stack[-1][1] if prefix_stack else None

            if item.rstrip().endswith(':'):
                # This item introduces a sub-list — push as new prefix, don't add as requirement
                combined = f"{prefix} {item}" if prefix else item
                if prefix or NORMATIVE_RE.search(item):
                    prefix_stack.append((indent, combined))
            elif prefix:
                last_sentence = split_sentences(prefix)[-1]
                prefix_is_normative = bool(NORMATIVE_RE.search(last_sentence))
                if prefix_is_normative or NORMATIVE_RE.search(item):
                    add_req(f"{prefix} {item}")
                # else: illustrative example item, skip
            elif NORMATIVE_RE.search(item):
                add_req(item)
            continue

        # Non-list line clears the prefix stack
        prefix_stack.clear()
        paragraph_lines.append(line.strip())

    flush_paragraph()
    return requirements


def load_requirements(spec_path: str) -> list[Requirement]:
    return extract_requirements(spec_path)


def requirements_to_json(reqs: list[Requirement]) -> str:
    return json.dumps([asdict(r) for r in reqs], indent=2)
