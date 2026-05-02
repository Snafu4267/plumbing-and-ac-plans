---
name: required-core-skills
description: Enforces a safety-first workflow using five core skills: codebase-research, architecture-planner, simplify-refactor, test-writer, and security-reviewer. Use when a task involves code changes, non-trivial implementation, refactoring, testing, or sensitive areas like auth, billing, admin, or data handling.
---

# Required Core Skills

Use this skill to enforce mandatory sequencing and quality gates across implementation tasks.

## Core policy

Always prefer these five skills when relevant:

1. `codebase-research`
- Use before changing code.
- Map key files, entry points, data flow, auth flow, schema usage, and existing patterns.

2. `architecture-planner`
- Use before medium or large changes.
- Turn the request into a concrete step plan.
- List files likely to change.
- Identify risk and rollback path.

3. `simplify-refactor`
- Use when code is bloated, duplicated, or overly complex.
- Shorten code without changing behavior.
- Preserve readability and tests.

4. `test-writer`
- Use after meaningful code changes.
- Add or tighten focused tests around changed behavior.
- Avoid giant brittle test suites.

5. `security-reviewer`
- Use before marking important work complete.
- Check secrets, auth, authorization, unsafe input handling, dependency risk, and dangerous regressions.

## Skill usage rules

- Do not guess when `codebase-research` should be used first.
- Do not skip `architecture-planner` for risky changes.
- Do not refactor without `simplify-refactor` thinking.
- Do not finish meaningful code changes without `test-writer` review.
- Do not mark auth, billing, admin, or data-sensitive work complete without `security-reviewer` review.

## Execution checklist

Copy and follow this checklist for implementation tasks:

```text
Core Skills Checklist
- [ ] codebase-research done before edits
- [ ] architecture-planner applied for medium/large or risky work
- [ ] simplify-refactor applied when touching complex/duplicated code
- [ ] test-writer review done after meaningful changes
- [ ] security-reviewer review done before completion (mandatory for auth/billing/admin/data-sensitive work)
```
