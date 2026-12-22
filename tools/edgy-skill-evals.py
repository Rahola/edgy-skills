#!/usr/bin/env python3
"""
edgy-skill-evals.py — Deterministic lint of skill eval case files (skills/**/evals/**/case.yaml).

The case files use the agent-testsuite CasesFile format (Rahola/agent-suite,
packages/agent-testsuite .../skilltest.py): collection + skills[] with
triggers[] and tasks[]. This script checks the schema and the registry
references WITHOUT calling a model, so it runs on every PR via check.sh.
The model-based run (agent-suite skilltest) happens only on tagged releases.

Usage:
  python3 tools/edgy-skill-evals.py            # lint all eval case files
  python3 tools/edgy-skill-evals.py <path>...  # lint specific files

Exit 1 on any error, 0 when everything is valid (or no evals exist yet).
"""

import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
REGISTRY = REPO / "registry.yaml"
SKILL_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TASK_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ALLOWED_EXPECT_KEYS = {"output_contains", "output_not_contains"}


def load_registry_ids() -> dict[str, str]:
    data = yaml.safe_load(REGISTRY.read_text(encoding="utf-8")) or {}
    return {s["id"]: s.get("path", "") for s in data.get("skills", [])}


def lint_case_file(path: Path, registry: dict[str, str]) -> list[str]:
    errors: list[str] = []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return [f"{path}: invalid YAML: {exc}"]
    if not isinstance(data, dict):
        return [f"{path}: top level must be a mapping"]

    collection = data.get("collection")
    if not isinstance(collection, str) or not collection:
        errors.append(f"{path}: 'collection' must be a non-empty string")

    skills = data.get("skills")
    if not isinstance(skills, list) or not skills:
        errors.append(f"{path}: 'skills' must be a non-empty list")
        return errors

    for skill in skills:
        if not isinstance(skill, dict):
            errors.append(f"{path}: each entry in 'skills' must be a mapping")
            continue
        sid = skill.get("id")
        if not isinstance(sid, str) or not SKILL_ID_PATTERN.match(sid):
            errors.append(f"{path}: skill id {sid!r} must match {SKILL_ID_PATTERN.pattern}")
            continue
        if sid not in registry:
            errors.append(f"{path}: skill id '{sid}' is not in registry.yaml")
            continue
        # The case file must live inside that skill's own directory
        skill_dir = (REPO / registry[sid]).resolve()
        if skill_dir not in path.resolve().parents:
            errors.append(f"{path}: case file must live under {registry[sid]}/evals/")

        triggers = skill.get("triggers", [])
        if not isinstance(triggers, list):
            errors.append(f"{path}: '{sid}.triggers' must be a list")
            continue
        for i, t in enumerate(triggers):
            if not isinstance(t, dict):
                errors.append(f"{path}: {sid}.triggers[{i}] must be a mapping")
                continue
            if not isinstance(t.get("prompt"), str) or not t["prompt"].strip():
                errors.append(f"{path}: {sid}.triggers[{i}].prompt must be a non-empty string")
            if not isinstance(t.get("should_trigger"), bool):
                errors.append(f"{path}: {sid}.triggers[{i}].should_trigger must be true/false")

        tasks = skill.get("tasks", [])
        if not isinstance(tasks, list):
            errors.append(f"{path}: '{sid}.tasks' must be a list")
            continue
        seen_task_ids: set[str] = set()
        for i, task in enumerate(tasks):
            where = f"{sid}.tasks[{i}]"
            if not isinstance(task, dict):
                errors.append(f"{path}: {where} must be a mapping")
                continue
            tid = task.get("id")
            if not isinstance(tid, str) or not TASK_ID_PATTERN.match(tid):
                errors.append(f"{path}: {where}.id {tid!r} must match {TASK_ID_PATTERN.pattern}")
            elif tid in seen_task_ids:
                errors.append(f"{path}: {where}.id '{tid}' is duplicated")
            else:
                seen_task_ids.add(tid)
            if not isinstance(task.get("prompt"), str) or not task["prompt"].strip():
                errors.append(f"{path}: {where}.prompt must be a non-empty string")
            expect = task.get("expect")
            if not isinstance(expect, dict):
                errors.append(f"{path}: {where}.expect must be a mapping")
                continue
            unknown = set(expect) - ALLOWED_EXPECT_KEYS
            if unknown:
                errors.append(
                    f"{path}: {where}.expect has keys not allowed in skill tests "
                    f"(only output_contains/output_not_contains): {sorted(unknown)}"
                )
            for key in ALLOWED_EXPECT_KEYS & set(expect):
                val = expect[key]
                if not isinstance(val, list) or not all(isinstance(s, str) and s for s in val):
                    errors.append(f"{path}: {where}.expect.{key} must be a list of non-empty strings")

    return errors


def main() -> int:
    targets = [Path(a) for a in sys.argv[1:]]
    if not targets:
        targets = sorted((REPO / "skills").rglob("evals/**/case.yaml"))

    if not targets:
        print("edgy-skill-evals: no eval case files found (skills/**/evals/**/case.yaml) — OK")
        return 0

    registry = load_registry_ids()
    all_errors: list[str] = []
    for path in targets:
        all_errors.extend(lint_case_file(path, registry))

    print(f"edgy-skill-evals: tarkistetaan {len(targets)} eval-tapaustiedosto(a)...")
    for path in targets:
        try:
            shown = path.resolve().relative_to(REPO)
        except ValueError:
            shown = path
        print(f"  {shown}")
    if all_errors:
        print()
        for e in all_errors:
            print(f"✗ {e}")
        print(f"\n{len(all_errors)} virhettä.")
        return 1
    print("\n✓ Kaikki eval-tapaukset valideja.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
