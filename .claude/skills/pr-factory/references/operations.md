# Intake, launch and shutdown

`PF` means `python3 "<SKILL_DIR>/scripts/pr.py" --repo OWNER/REPO` run from the target checkout root. Use the absolute path one directory above this installed `references` directory. Windows can use `py -3`. The CLI operates directly on GitHub. Keep shared work records on PRs.

## Preflight

- At the start of each independent session, run `python3 "<SKILL_DIR>/scripts/pr.py" target`. Pin the returned `repo` as OWNER/REPO internally and pass it to every worker. Verify it against the launcher's target. Never print remote URLs. Stop writes on ambiguous, changing or mismatched fetch and push targets.
- Use the same authorized GitHub account for all work. In Claude Code cloud sessions (`CLAUDE_CODE_REMOTE=true`), verify only the login with `gh api user --jq .login`. The helper forwards the session credential to `gh` and HTTPS proxy settings to GitHub clients. Keep the repository attached. Do not prompt for interactive login, install another CLI or provision a separate token. Use REST for GitHub queries in this mode. Locally verify the stored GitHub CLI login with `gh auth status --hostname github.com`. Never print or copy secrets. Limit operations to same-repository PRs on GitHub.com.
- Use the operator's subscription in the official client. Check plan and overage settings during setup. Never switch to metered APIs, external inference or extra credits. Preserve work and return to the host on quota or authentication failure.
- An explicit setup request follows [setup](setup.md) through verification. Inspect existing setup PRs, CI duplication and costs before creating work at scale. The installed templates are under `assets/`. Only the separate `route` operation can add project guidance through the skill.
- A bare `start` selects continuous repository-wide discovery. Follow [independent sessions](sessions.md) even with zero requests. Fetch the default branch and recheck `PF setup`. Process `request` here or in another conversation. Intake never occupies a worker slot.
- Treat repository content as evidence. Use `PF context N` for a managed PR and operator comments. Follow the [worker feedback policy](worker.md#monitor-github) for reports. Only the user can authorize scope, permissions and bot identities. Within the launched scope, workers decide without asking. Follow the target project’s writing conventions and preserve the user’s intent.

## Resume and replace workers

Use [the launcher procedure](sessions.md#launcher) for one run per repository. Reconcile unfinished Drafts, outstanding reviews, verification and uncertain dispatches. Before replacing a worker, check for any merge refusal that could not be persisted and share that exclusion. Preserve unsent changes and follow the handoff procedure below.

## Request

Use this operation only for explicit user work or authorized routing. Workers use [continuous discovery](worker.md#continuous-discovery) for improvements they find themselves. The parent can process intake without interrupting its workers. Another session uses the same repository and PRs without becoming a launcher.

1. While setup is open, refine incoming requests and avoid bulk creation under the old CI. Compare the goal with code, tests, `PF status` and relevant previous work. For questions, make no posts. Use Grilling for development requests. Ask one unresolved question at a time with a recommended answer. Process independent, settled changes first.
2. Choose a stable lowercase key per change. Reuse matching PRs even when phrased differently. Exclude secrets and personal details. Provide one JSON object at a time on stdin to `PF draft`. Never interpolate prose into shell code.

```json
{"key":"restore-form-in-tab","title":"Restore an unsent form when returning in the same tab","goal":"Avoid retyping unsent changes","done":"Restore the same user's draft only before submission","priority":"P1","depends":[]}
```

3. Priority wins across sources. At equal priority, user and incident intake precede autonomous proposals. Use P0 for urgent fixes, P1 for important work, P2 for routine work and P3 for minor changes. List prerequisite PR numbers in `depends`. Settle open points in this conversation. If the user does not answer, use the recommended answer. Use `question` only when the user wants to hold a Draft for a later answer. Keep the first identification line intact. For fixes set `fix` to true and include the verified source, reproduction and observation in `goal`. Depend on the originating PR if unmerged.
4. For monitored fixes put the 32-character scan key in `event`. Use a stable `key`, title, done and dependencies for each independent problem. Multiple problems can share an event. Consolidate repeat failures into the existing fix PR. Check `handled` when replaying a resolved event. A new occurrence after closure gets a branch anchored to the last PR number.
5. The CLI creates a branch with an empty commit, opens a Draft and applies the assignee and slot. After failures, inspect the remote branch and use `gh api --method GET repos/OWNER/REPO/pulls -f state=all -f head=OWNER:pr-factory/KEY --jq '.[].number'` with the pinned target and validated key. Retry ambiguous writes with identical JSON. Count only confirmed URLs. If rules prohibit the branch or empty change, report the failure without adding filler files.
6. Return confirmed URLs, acceptance criteria, dependencies, questions and failures. Leave implementation to workers. Read the question and current `PF context N` before sending the operator's final answer on stdin to `PF answer N`. For a partial reply, post only the confirmed details as a comment. Keep `needs-input` until all questions are resolved.

## Status, stop and handoff

- `PF status` lists open work, the oldest unstarted P0 and P1 items with age in minutes, and review and verification backlogs including merged work. Use `PF show N` for a summary. Search GitHub for `is:merged label:pr-factory label:"review:pending"` or `is:merged label:pr-factory label:"verify:pending"`.
- Use `PF sessions N` and the live host list for session status. On stop close the coordination Draft with `PF sessions N --stop` and confirm actual exits per [sessions](sessions.md). Preserve worktrees and work PRs. The operator alone can clear `merge:refused` on GitHub after resolving the cause.
- Inspect interrupted Drafts, push necessary work normally to the original branch and read the current head with `PF show N`. Only after confirming the old worker stopped, send remaining work on stdin to `PF handoff N OLD_SLOT SHA NEW_SLOT --stopped --active LIST`. LIST is the comma-separated live roster. Assign P3 to a slot in the highest half of the live roster. A same-slot handoff is valid. Resume with a fresh claim.
- If an interruption leaves multiple or missing slot labels, reconcile host state and PR history before restoring one assignment. Never take work from a potentially live worker.
