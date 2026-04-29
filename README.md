# spec-coverage

A CLI tool for tracking [Web Platform Test (WPT)](https://web-platform-tests.org/) coverage against normative requirements in web specifications.

Given a `.md` spec file, it extracts every MUST/SHOULD/SHALL/MAY clause, assigns each a stable ID, and helps you track which requirements have tests, which are missing, and which tests have gone stale because the spec changed.

## Features

- **Extract** normative requirements from a Markdown spec with stable, hash-based IDs
- **Analyse** conditional requirements with AI — flag incomplete clauses and suggest splits
- **Generate** WPT test stubs, one file per section
- **Match** existing hand-written tests to requirements using AI
- **Status** report showing covered, suggested, missing, and stale requirements

## Installation

```bash
pip install anthropic
```

Set your Anthropic API key (required for `--analyse`, `--smart`, and `match`):

```bash
export ANTHROPIC_API_KEY=your-key
```

## Usage

### Extract requirements

List all normative requirements from a spec:

```bash
python3 -m spec_coverage extract spec.md
```

Use AI to flag conditional requirements that may need splitting or are incomplete:

```bash
python3 -m spec_coverage extract spec.md --analyse
```

Output as JSON:

```bash
python3 -m spec_coverage extract spec.md --json
```

### Generate test stubs

Generate WPT stub files, one per section:

```bash
python3 -m spec_coverage generate spec.md --output path/to/tests/
```

Use AI to generate specific Server Setup / Client Setup / Check comments:

```bash
python3 -m spec_coverage generate spec.md --output path/to/tests/ --smart
```

Limit to a specific section:

```bash
python3 -m spec_coverage generate spec.md --output path/to/tests/ --section "Handling Failures"
```

Each generated stub contains a `// [matched-req-id]` annotation linking the test to its requirement. Once you've verified the test is correct, change it to `// [req-id]` to mark it as confirmed.

### Match existing tests to requirements

Scan hand-written tests and use AI to annotate them with `// [matched-req-id]` comments:

```bash
python3 -m spec_coverage match spec.md --tests path/to/tests/
```

Each match includes a confidence level (`high`, `medium`, `low`). Review the diff and promote annotations you agree with from `// [matched-req-id]` to `// [req-id]`.

### Coverage status

Show which requirements are covered, suggested, missing, or stale:

```bash
python3 -m spec_coverage status spec.md --tests path/to/tests/
```

Output:

```
## Negotiating WAICT Support
  [✓] negotiating-waict-support:8bea7652
       User-agents SHOULD signal that they support WAICT...
  [?] negotiating-waict-support:effd2798
       If user-agents include a Sec-CH-WAICT header...
  [✗] negotiating-waict-support:dcbac32b
       Servers MUST tolerate unknown integers...

──────────────────────────────────────────────────
  ✓ Covered:   1/3
  ? Suggested: 1/3
  ✗ Missing:   2/3
```

| Symbol | Meaning |
|--------|---------|
| `✓` | Confirmed — has a `// [req-id]` annotation written or approved by a human |
| `?` | Suggested — has a `// [matched-req-id]` annotation from AI, needs review |
| `✗` | Missing — no test found |
| `!` | Stale — annotation exists but the requirement ID no longer matches the spec (spec text changed) |

## Requirement IDs

Each requirement gets a stable ID of the form `section-slug:sha256-8chars`, e.g. `negotiating-waict-support:8bea7652`. The hash is derived from the requirement text, so:

- IDs are stable across spec reordering
- IDs change when the requirement text changes
- Stale annotations (IDs that no longer exist in the spec) are flagged by `status`

## Annotation format

Add a comment above a `promise_test` to link it to a requirement:

```js
// [negotiating-waict-support:8bea7652]
promise_test(async t => {
  // ...
}, 'UA sends Sec-CH-WAICT header');
```

AI-generated annotations use a `matched-` prefix until reviewed:

```js
// [matched-negotiating-waict-support:8bea7652]  confidence:high
promise_test(async t => {
  // ...
}, 'UA sends Sec-CH-WAICT header');
```
