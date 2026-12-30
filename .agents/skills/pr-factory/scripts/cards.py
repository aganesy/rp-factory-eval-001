"""Refuse approval requests in unattended workers. Never authorize a host action."""
import json
import sys

WORKER = "Independent PR-Factory session."
MESSAGE = ("Refused automatically: this call needs an approval, and nobody watches a PR-Factory worker. "
           "Do not wait, ask or seek another route to the same action. If only the form of a harmless command was "
           "the problem, use the file and search tools, a simple command with literal paths or a script in a "
           "temporary directory. Otherwise leave the step out, note it on the PR and continue with other work.")


def first_prompt(transcript):
    with open(transcript, encoding="utf-8") as lines:
        for line in lines:
            entry = json.loads(line)
            if entry.get("type") != "user":
                continue
            content = entry["message"]["content"]
            if isinstance(content, str):
                return content
            return "\n".join(x.get("text", "") for x in content if x.get("type") == "text")
    return ""


def decide(call):
    if first_prompt(call["transcript_path"]).lstrip().startswith(WORKER):
        return dict(behavior="deny", message=MESSAGE)


if __name__ == "__main__":
    try:
        decision = decide(json.load(sys.stdin))
        if decision:
            print(json.dumps(dict(hookSpecificOutput=dict(hookEventName="PermissionRequest", decision=decision))))
    except Exception as error:  # Without a decision Claude Code shows its card.
        print(f"PR-Factory cards: {error}", file=sys.stderr)
