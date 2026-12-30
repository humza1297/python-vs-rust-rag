---
name: checkpoint-review
description: Use when a checkpoint (a piece of work that can be verified by running it) is finished in this project, before starting the next one, and before opening a milestone pull request.
---

# Checkpoint review

Two independent subagents review the work. A checkpoint is complete only when both pass.

1. **Verify.** Run the tests and the checkpoint's own check. Fix failures before going on.
2. **Record.** Make sure every decision made so far is in `decisions.md`.
3. **Collect the scope.**
   - Checkpoint: everything since the last reviewed commit, including uncommitted and untracked files.
   - Milestone PR: `git diff main...HEAD`, and tell the code reviewer "full review".
4. **Dispatch both agents in parallel, in one message:**

   | Agent | Give it |
   |---|---|
   | `code-reviewer` | The scope, and what the checkpoint should do |
   | `goal-drift-reviewer` | The scope, and the current milestone |

   Pass facts only, not your opinion of the work. If an agent type is not available, use `general-purpose` and tell it to follow `.claude/agents/<name>.md`.
5. **Act on the results.**

   | Result | Action |
   |---|---|
   | Critical or Important finding | Check it is real, fix it, then rerun that agent |
   | Minor finding | Fix it, or list it in the PR |
   | Drift: the code is wrong | Fix the code, then rerun that agent |
   | Drift: the direction changed | Ask the user, record the answer in `decisions.md`, then rerun that agent |

   Never edit `decisions.md` just to make drift go away.
6. **Report** in this format:

   | Review | Verdict | Fixed | Still open |
   |---|---|---|---|
   | Code | | | |
   | Goal drift | | | |
