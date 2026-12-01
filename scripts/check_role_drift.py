#!/usr/bin/env python3
"""Fail when a role's defaults, argument_specs and README variable tables disagree.

Per role under roles/ the following is checked:

* every key in defaults/main.yml has an option in meta/argument_specs.yml;
* every spec option has a defaults key, unless it is `required: true`
  (such variables, e.g. base_hostname, deliberately have no default);
* a spec `default:` must equal the value in defaults/main.yml (raw YAML value,
  so templated defaults such as "{{ base_http_proxy }}" must match literally);
  a spec option without `default:` is allowed (e.g. version pins);
* every variable appears in the README's variable tables (first column), and
  the README documents no variable that exists in neither defaults nor spec.

Run without arguments from anywhere inside the repository.
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLES = ROOT / "roles"
# Variable names in the first column of a markdown table row, e.g. | `foo_bar` | ... |
ROW_RE = re.compile(r"^\|\s*(?P<cell>[^|]+?)\s*\|")
TOKEN_RE = re.compile(r"`([a-z][a-z0-9_]*)`")


def load(path):
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def readme_variables(readme, prefix):
    names = set()
    for line in readme.read_text(encoding="utf-8").splitlines():
        match = ROW_RE.match(line)
        if not match:
            continue
        for token in TOKEN_RE.findall(match.group("cell")):
            if token.startswith(prefix):
                names.add(token)
    return names


def check_role(role):
    errors = []
    defaults = load(role / "defaults" / "main.yml") or {}
    specs = load(role / "meta" / "argument_specs.yml") or {}
    options = {}
    for entry in (specs.get("argument_specs") or {}).values():
        options.update(entry.get("options") or {})

    for name in sorted(set(defaults) - set(options)):
        errors.append(f"{name}: in defaults/main.yml but missing from meta/argument_specs.yml")
    for name in sorted(set(options) - set(defaults)):
        if not options[name].get("required", False):
            errors.append(f"{name}: spec option has no defaults/main.yml key and is not `required: true`")
        elif "default" in options[name]:
            errors.append(f"{name}: required option must not declare a spec default")
    for name in sorted(set(defaults) & set(options)):
        if "default" in options[name] and options[name]["default"] != defaults[name]:
            errors.append(
                f"{name}: spec default {options[name]['default']!r} differs from defaults/main.yml value {defaults[name]!r}"
            )

    readme = role / "README.md"
    if not readme.is_file():
        errors.append("README.md is missing")
        return errors
    documented = readme_variables(readme, role.name + "_")
    known = set(defaults) | set(options)
    for name in sorted(known - documented):
        errors.append(f"{name}: not documented in README.md variable tables")
    for name in sorted(documented - known):
        errors.append(f"{name}: documented in README.md but not in defaults/main.yml or meta/argument_specs.yml")
    return errors


def main():
    failed = False
    for role in sorted(p for p in ROLES.iterdir() if p.is_dir()):
        for error in check_role(role):
            failed = True
            print(f"roles/{role.name}: {error}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
