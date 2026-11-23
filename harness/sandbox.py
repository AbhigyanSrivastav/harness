import tempfile
from pathlib import Path

# True physical path of project folder (symlinks resolved so Seatbelt matches it)
PROJECT = Path.cwd().resolve()

# True physical path of macOS's temp folder (turns /var/... into /private/var/...)
TMP_DIR = Path(tempfile.gettempdir()).resolve()

# Where `uv` stores downloaded packages/cache so `uv run` works inside the sandbox
UV_CACHE = (Path.home() / ".cache" / "uv").resolve()

# File path in the temp folder where we save the `.sb` rules file for `sandbox-exec -f`
PROFILE_PATH = TMP_DIR / "harness_seatbelt.sb"

SEATBELT_PROFILE = f"""
(version 1)
(deny default)

(allow process-exec process-fork signal)
(allow sysctl-read)
(allow file-read*)
(deny network*)

(allow file-write*
    (subpath "{PROJECT}")
    (subpath "{TMP_DIR}")
    (subpath "/private/tmp")
    (subpath "{UV_CACHE}")
    (literal "/dev/null")
)

(deny file-write*
    (subpath "{PROJECT}/.git")
)
"""

def wrap_cmd(cmd: str) -> list[str]:
    """Wrap a shell command in sandbox-exec"""
    # Save the sandbox rules to a temp file so macOS can read them
    PROFILE_PATH.write_text(SEATBELT_PROFILE, encoding="utf-8")
    # Return the command list that runs `cmd` inside the sandboxed shell
    return [
        "sandbox-exec",
        "-f", str(PROFILE_PATH),  # -f (file): load the sandbox rules from this file path
        "/bin/sh",
        "-c", cmd,                # -c (command): run the string `cmd` and exit (don't open an interactive shell)
    ]