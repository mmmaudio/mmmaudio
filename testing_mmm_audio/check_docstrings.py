"""Checks that every public function, struct and trait in mmm_audio has a docstring, using the warnings of `mojo doc`.

Struct fields, constants and modules are allowed to have no docstring. Anything marked @doc_hidden is skipped by `mojo doc`.

    pixi run check_docstrings
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
WARNING = re.compile(r"^\S+:\d+:\d+: warning: .*doc string", re.IGNORECASE)
# What the line of source code under a warning starts with, if it doesn't need a docstring
OPTIONAL = ("var ", "comptime ")

# Every line with "# missing" has to be found, and nothing else. See `self_test`.
SELF_TEST_SOURCE = '''
struct Undocumented: # missing
    var field: Int

    def __init__(out self): # missing
        self.field = 0

def undocumented(): # missing
    pass

def documented():
    """This one has a docstring."""
    pass
'''


def check_for_docstrings(path: str) -> list[str]:
    """Return the docstring warnings of a Mojo file or package, each with the line of source code it is about."""
    with tempfile.TemporaryDirectory() as tmp:
        command = ["mojo", "doc", "--diagnose-missing-doc-strings", path, "-o", str(Path(tmp) / "docs.json")]
        result = subprocess.run(command, capture_output=True, text=True)

    output = ANSI_ESCAPE.sub("", result.stdout + result.stderr)
    if result.returncode != 0:
        print(f"⚠️ `{' '.join(command)}` exited with code {result.returncode}:\n\n{output}", file=sys.stderr)
        sys.exit(1)

    lines = output.splitlines()
    warnings = []
    for i, line in enumerate(lines):
        source = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if WARNING.match(line) and "public module" not in line and not source.startswith(OPTIONAL):
            warnings.append(f"{line}\n    {source}")
    return warnings


def self_test():
    """Make sure that missing docstrings are found, in case a new version of Mojo words its warnings differently."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "self_test.mojo"
        path.write_text(SELF_TEST_SOURCE)
        warnings = check_for_docstrings(str(path))
    found = sorted(int(w.split(".mojo:")[1].split(":")[0]) for w in warnings)
    expected = [i for i, line in enumerate(SELF_TEST_SOURCE.splitlines(), 1) if "# missing" in line]
    if found != expected:
        print(f"❌ This check no longer works: it should find missing docstrings on lines {expected} of its test file, but found {found}. "
              "The warnings of `mojo doc` have probably changed.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    self_test()
    warnings = check_for_docstrings("mmm_audio")
    if warnings:
        print("\n\n".join(warnings), file=sys.stderr)
        print(f"\n❌ Failed: Found {len(warnings)} docstring warning(s).", file=sys.stderr)
        sys.exit(1)
    print("🎉 All function, struct and trait docstrings are complete.")
