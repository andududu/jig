"""One isolated Codex answer using this Mac's existing ChatGPT sign-in."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

MODEL, EFFORT = "gpt-6-luna", "low"


def ask(prompt, photo=None):
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex is missing on this computer.")
    if not Path("/usr/bin/sandbox-exec").exists():
        raise RuntimeError("This computer cannot isolate Codex from the project.")
    binary = str(Path(codex).resolve())
    repo = Path(__file__).resolve().parents[1]
    home = Path.home()
    # The CLI's read-only mode alone would still let it read the checkout.
    # Deny the project, global agent instructions and launching other programs.
    profile = f"""(version 1)(allow default)
        (deny file-read* file-write* (subpath {json.dumps(str(repo))})
            (literal {json.dumps(str(home / '.codex/AGENTS.md'))}))
        (deny process-exec (require-not (literal {json.dumps(binary)})))"""
    cli = ["/usr/bin/sandbox-exec", "-p", profile, binary]
    with tempfile.TemporaryDirectory() as folder:
        options = dict(cwd=folder, env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
                       capture_output=True, text=True)
        try:
            login = subprocess.run(cli + ["login", "status"], timeout=4, **options)
            if login.returncode or "Logged in using ChatGPT" not in login.stderr + login.stdout:
                raise RuntimeError("Codex needs a ChatGPT sign-in on this computer.")
            args = ["exec", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
                    "--ephemeral", "--no-subagents", "--sandbox", "read-only", "-m", MODEL,
                    "-c", f'model_reasoning_effort="{EFFORT}"', "-c", 'web_search="disabled"',
                    "-c", 'approval_policy="never"', "-c", "project_doc_max_bytes=0"]
            for feature in ("shell_tool", "apps", "hooks", "plugins", "shell_snapshot"):
                args.extend(["--disable", feature])
            if photo is not None:
                from PIL import Image
                image = Path(folder) / "top.png"
                Image.fromarray(photo).save(image)
                args.extend(["--image", str(image)])
            result = subprocess.run(cli + args + ["-"], input=prompt, timeout=20, **options)
        except subprocess.TimeoutExpired:
            raise RuntimeError("Codex took too long to answer.") from None
        except OSError:
            raise RuntimeError("Codex could not start on this computer.") from None
        if result.returncode:
            error = result.stderr.lower()
            if any(s in error for s in ("unauthorized", "sign in", "401", "login required")):
                raise RuntimeError("Codex needs a fresh ChatGPT sign-in.")
            if "usage limit" in error or "rate limit" in error:
                raise RuntimeError("Codex has reached its usage limit.")
            raise RuntimeError("Codex could not return a plan. Check its connection and sign-in.")
        return result.stdout.strip()
