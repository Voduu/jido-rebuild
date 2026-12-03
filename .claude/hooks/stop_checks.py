"""Stop hook: run the CI checks when Claude Code ends a turn.

Claude Code runs this script on the Stop event and passes a JSON
object on stdin. The script runs ruff check, ruff format --check and
pytest, the same checks as CI. They run with the project's virtual
environment at .venv when it exists, and otherwise with the Python
interpreter that runs the script. Claude Code does not activate the
virtual environment for hooks, so the script looks for it itself.

Exit codes follow the Claude Code hook contract:
- 0: every check passed, or the loop guard applies. Claude stops.
- 2: a check failed. The output goes to stderr, and Claude Code
  feeds it back so Claude keeps working.

Loop guard: Claude Code sets ``stop_hook_active`` to true when the
turn is already a continuation caused by this hook. The script then
exits 0, so a failure Claude cannot fix stops after one repeat.
"""

import json
import subprocess
import sys
from pathlib import Path

EXIT_ALLOW_STOP = 0
EXIT_BLOCK_STOP = 2

LOOP_GUARD_FIELD = "stop_hook_active"

# The script sits in <project>/.claude/hooks/, so the project root is
# two folders up. The checks run there whatever the hook's cwd is.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# The interpreter of the project's virtual environment. It has ruff
# and pytest installed, while the system Python may not.
VENV_PYTHON = PROJECT_ROOT / ".venv" / "bin" / "python"

# Each check is a display name and the module arguments for
# "python -m". The order matches the CI workflow.
CHECKS: list[tuple[str, list[str]]] = [
    ("ruff check", ["ruff", "check"]),
    ("ruff format --check", ["ruff", "format", "--check"]),
    ("pytest", ["pytest"]),
]


def read_hook_input(raw_text: str) -> dict[str, object]:
    """Parse the hook's stdin text into a dictionary.

    A hand run passes no input or text that is not a JSON object.
    Both count as an empty input, so the checks still run.
    """
    if not raw_text.strip():
        return {}
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return parsed


def is_loop_guard_set(hook_input: dict[str, object]) -> bool:
    """Return True when this stop already follows a hook block."""
    return hook_input.get(LOOP_GUARD_FIELD) is True


def choose_interpreter() -> str:
    """Return the path of the Python interpreter for the checks.

    The project's .venv interpreter wins when it exists. Otherwise
    the interpreter that runs this script is used.
    """
    if VENV_PYTHON.exists():
        return str(VENV_PYTHON)
    return sys.executable


def run_check(
    interpreter: str, module_args: list[str]
) -> subprocess.CompletedProcess:
    """Run one check as "<interpreter> -m <module_args>"."""
    return subprocess.run(
        [interpreter, "-m", *module_args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def report_failure(
    check_name: str, result: subprocess.CompletedProcess
) -> None:
    """Write a failed check's name and full output to stderr."""
    print(
        f"=== {check_name} failed (exit {result.returncode}) ===",
        file=sys.stderr,
    )
    if result.stdout:
        print(result.stdout, file=sys.stderr)
    if result.stderr:
        print(result.stderr, file=sys.stderr)


def main() -> int:
    """Run every check and return the hook's exit code."""
    hook_input = read_hook_input(sys.stdin.read())
    if is_loop_guard_set(hook_input):
        return EXIT_ALLOW_STOP

    interpreter = choose_interpreter()
    any_check_failed = False
    for check_name, module_args in CHECKS:
        result = run_check(interpreter, module_args)
        if result.returncode != 0:
            report_failure(check_name, result)
            any_check_failed = True

    if any_check_failed:
        return EXIT_BLOCK_STOP
    return EXIT_ALLOW_STOP


if __name__ == "__main__":
    sys.exit(main())
