# python-to-java

**English** | [简体中文](README.zh-CN.md)

> **Migrate an existing Python project to Java — with its functionality, interfaces, inputs and outputs unchanged.**
> It is a translation: whatever Python produces, Java produces. It is **not** a rewrite of the features in Java.

`python-to-java` is an Agent Skill for Claude Code and Codex. After a one-round intake (goals and scope, acceptance
criteria, commit policy), the skill does the work itself: it researches the environment and dependencies, builds the
parity judges, translates batch by batch along the dependency graph, runs adversarial reviews and full regressions,
reconciles across platforms, validates end to end against a real model, and hands over. Each phase ends at a gate that
needs your sign-off; in between, it runs on its own.

## Migration, not rewrite

This is why the skill exists, and what sets it apart from other "Python to Java" tools:

| | Migration (this skill) | Rewrite (the common approach) |
| --- | --- | --- |
| Specification | The Python baseline is the only specification | A new design |
| Behavior | Whatever Python outputs, Java outputs — byte for byte, down to log text, prompts, error messages, float formatting and JSON key order | "Mostly the same", improved along the way |
| Old bugs | Reproduced and registered; not fixed during the migration | Quietly fixed |
| Code structure | Module paths map one to one; no refactoring, no renaming | Reorganized to target-language idioms |
| Dependencies | The skill inventories Python dependencies, researches and verifies Java equivalents, and **starts only after you confirm; the list is frozen afterwards** | Chosen while writing |
| Definition of done | The judges report 0 mismatches | It runs, tests pass |
| Code generator | No. Every translation rule is backed by differential probes and per-case reconciliation | One-shot generation |

Why can't a rewrite keep behavior unchanged? Because behavior hides in details: `round(2.5)` is `2` in Python, `len("😀")`
is `1`, `format(2.675, ".2f")` is `2.67`, `json.dumps` formats floats unlike anything in Java, and the range of years
`datetime.fromtimestamp` accepts on Windows differs from Linux. A rewrite changes all of this silently, and nobody
notices. This skill catches each one with judges.

## How it enforces "unchanged": three judge layers + eight gates

- **Module layer**: generate large seeded corpora per module, record the baseline on the Python version, run the same
  corpus on Java, compare case by case.
- **Interface layer**: record and replay HTTP calls against the real service; compare byte for byte after masking only the
  fields that necessarily differ (timestamps, durations, session ids).
- **Loopback services**: local stand-ins for external dependencies (model gateways, vector stores) drive both versions
  with the same fixed responses.
- **Cross-platform check package**: a self-contained zip that runs on another machine (e.g. a Windows dev box) and
  compares against the Python behaviour *on that system*.
- **Real-model end to end**: a recording proxy captures the model responses Python received; Java replays the same
  responses. A full replay hit is the decisive evidence.

Eight gates: charter → feasibility **and environment/dependency sign-off** → judge validation (original passes clean,
deliberately broken code is caught) → rulebook review → per-batch commit after acceptance → cross-platform green →
end-to-end parity → handover. Nothing proceeds past a gate without it.

## What you do

1. Answer one round of questions (two to three rounds, at most four questions each, all with recommended defaults).
2. Confirm the environment and dependency list the skill researched (JDK, framework, every library version). If your
   company mandates versions, or you want a different library, your choice wins and is recorded.
3. Sign off at the eight gates; say "commit" after accepting each batch.

Everything else — dependency inventory, equivalent-library research, judges, translation, reviews, regressions, check
packages, reports — is done by the skill.

## Install

Requirements: Python 3.10+ (the three bundled scripts use only the standard library); a target JDK and Maven that can be
installed locally with access to a Maven mirror; the Python project under migration must run locally (needed to record
baselines).

**Claude Code**

```bash
git clone https://github.com/zhouhao-learning/python-to-java ~/.claude/skills/python-to-java
```

**Codex**

```bash
git clone https://github.com/zhouhao-learning/python-to-java ~/.agents/skills/python-to-java
```

You can also clone anywhere and symlink; both tools read the same `SKILL.md`.

## Start

Open Claude Code or Codex in the root of the Python project and say:

```text
Use python-to-java to migrate this project to Java.
```

The skill reads the code first, asks the necessary questions, then follows the process above. Come back days later and
it resumes from whatever already exists under `migration/`.

## Bundled scripts

| Script | Purpose |
| --- | --- |
| `scripts/depmap.py` | Walks imports from the entry point to draw the module dependency graph: layers, cycles, reachable vs unreachable, batch order |
| `scripts/pyimports.py` | Inventories every third-party and standard-library module the reachable code uses (call sites, file counts, pinned versions) |
| `scripts/javacheck.py` | Reads class-file versions inside a jar to tell whether a Java library can run on the chosen JDK |

## Artifacts

Everything lives under `migration/` in the source repository: charter, feasibility report, dependency inventory and
mapping table, module dependency graph, rulebook, ledger (old bugs / open questions / TODOs / known differences), judge
scripts and corpora, probes, check packages. The Python baseline is never modified; the Java project is created where the
charter says.

## Read this first: honest limits

- **Validated end to end on one project**: a FastAPI service of roughly 40k lines and 100+ files (pydantic, httpx,
  pdfplumber, python-docx, tenacity, …) — 30 corpus groups, 170k+ cases, 0 mismatches; seven rounds on a real Windows
  machine, all green; real-model replay fully hit. The process is general, but other kinds of projects (Django/Flask,
  NumPy/Pandas-heavy data science, Celery, gRPC, desktop apps) have not been run.
- **Not zero-interaction**: one round of questions plus eight gates. By design — dependencies, the rulebook and every
  batch commit need a human signature, because changing dependencies midway can force migrated code to be redone.
- **Not every library has a Java equivalent**: libraries wrapping C/Rust code, or whose algorithm *is* the behavior
  (PDF table detection, tokenizers), must be ported line by line, which can be expensive. "Don't migrate" is a valid
  feasibility outcome.
- **Cost**: the reference migration took many sessions. Small projects take far less, but this is not a minutes-long job.
- **A model does the work**: weaker models may not follow the process faithfully.
- **Codex untested**: the format follows the official spec, but it has not been run end to end in Codex.

## Attribution and derivative works (required)

This repository is open source under the [MIT License](LICENSE). **Any derivative work — modified copies,
redistributions, integration into other skills or products — must carry an attribution notice.** This is what the MIT
clause "include the copyright and permission notice" means in practice:

1. Keep this repository's `LICENSE` file (the copyright and license notice).
2. Credit the source in your README, documentation or product description, for example:

   > Based on [python-to-java](https://github.com/zhouhao-learning/python-to-java) by zhouhao-learning (MIT License).

3. State what you changed, so readers do not mistake a modified version for the original.

## License

[MIT](LICENSE) © 2026 zhouhao-learning
