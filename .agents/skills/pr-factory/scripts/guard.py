"""Claude Code worker hooks for approval requests, limited tests and idle turns.

It acts only in worker sessions. PreToolUse refuses a command that runs a full test suite or a large part of it,
waits in the foreground or prints very large files.
Stop sends a worker back to work while its run is open. On an error here Claude Code goes on as without the hook.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import cards
import limits

TICKET = re.compile(r"Bind to GitHub operator \S+ in ([\w-]+/[\w.-]+)\. .*?Run PF join (\d+:\d+:\d+:[0-9a-f]{24}) once", re.S)
EXIT = "PR-Factory worker exit:"
# The helper's answers that tell a worker to stop.
OVER = ("session stopped", "retired session", "unrecognized launch", "different skill installation")
CONTINUE = ("This PR-Factory run is still open and nobody restarts an idle worker. Do not end your turn to wait for a "
            "background job, a check or activation. Finished jobs report themselves, and you can look at their output "
            "between tasks. Continue now with PF next, or with PF explore while you are not active yet. "
            f"Only if the user or the launcher told you to stop, or access or quota is gone, save your work and end your "
            f"last message with a line '{EXIT} REASON'.")
FINISH = ("This PR-Factory run is finishing. Before you exit, propose every verified finding that you have not submitted, "
          "commit and push unsent work to its Draft, and attach a patch without a claimed Draft as a comment on its Draft. "
          "See finish in references/worker.md. If nothing is left, end now.")


def before_tool(call):
    command, cwd = call["tool_input"].get("command", ""), call["cwd"]
    # The command may enter the worktree of a PR. Its tests are the same but for the change.
    tracked = subprocess.run(["git", "ls-files"], cwd=cwd, capture_output=True, text=True, timeout=10).stdout.splitlines()
    reason = limits.full_suite(command, cwd, tracked)
    advice = limits.ADVICE
    if not reason and not call["tool_input"].get("run_in_background"):
        reason = limits.idle(command)
        advice = ("Run the job itself in the background. It reports its end. Continue with PF next, a review or "
                  "PF explore now.")
    if not reason:
        reason = limits.flood(command, cwd)
        advice = "Search for the names you need and read only those line ranges. A full context costs about a minute."
    if reason:
        return dict(hookSpecificOutput=dict(hookEventName="PreToolUse", permissionDecision="deny",
                                            permissionDecisionReason=f"Refused: {reason}. {advice}"))


def on_stop(call, prompt):
    if any(line.strip().startswith(EXIT) for line in (call.get("last_assistant_message") or "").splitlines()[-3:]):
        return None
    repo, ticket = TICKET.search(prompt).groups()
    # Joining again writes nothing and also works before activation.
    result = subprocess.run([sys.executable, str(Path(__file__).with_name("pr.py")), "--repo", repo, "join", ticket],
                            # The helper needs the checkout root. The worker may have moved to another folder.
                            cwd=os.getenv("CLAUDE_PROJECT_DIR") or call["cwd"],
                            capture_output=True, text=True, timeout=45)
    if result.returncode and (any(x in result.stderr for x in OVER) or call.get("stop_hook_active")):
        return None
    if not result.returncode and '"finishing": true' in result.stdout:
        return None if call.get("stop_hook_active") else dict(decision="block", reason=FINISH)
    return dict(decision="block", reason=CONTINUE)


def decide(call):
    if call["hook_event_name"] == "PermissionRequest":
        decision = cards.decide(call)
        if decision:
            return dict(hookSpecificOutput=dict(hookEventName="PermissionRequest", decision=decision))
        return None
    prompt = cards.first_prompt(call["transcript_path"])
    if not prompt.lstrip().startswith(cards.WORKER):
        return None
    return on_stop(call, prompt) if call["hook_event_name"] == "Stop" else before_tool(call)


if __name__ == "__main__":
    try:
        decision = decide(json.load(sys.stdin))
        if decision:
            print(json.dumps(decision))
    except Exception as error:
        print(f"PR-Factory guard: {error}", file=sys.stderr)
