---
name: checkpoint-review
description: Use when a checkpoint (a piece of work that can be verified by running it) is finished in this project, before starting the next one, and before opening a milestone pull request.
---

# Checkpoint review

Three independent subagents review the work, and a fourth judges what they find. A checkpoint is complete only when all three pass.

1. **Verify.** Run the tests and the checkpoint's own check. Fix failures before going on.
2. **Record.** Make sure every decision made so far is in `decisions.md`, then commit. Reviews count only for that exact commit.
3. **Collect the scope.**
   - Checkpoint: everything since the last reviewed commit.
   - Milestone PR: `git diff main...HEAD`, and tell the code reviewer "full review".
4. **Dispatch the three agents in parallel, in one message:**

   | Agent | Give it |
   |---|---|
   | `code-reviewer` | The scope, and what the checkpoint should do |
   | `goal-drift-reviewer` | The scope, and the current milestone |
   | `tester` | How to run the checkpoint, and what it should do |

   Pass facts only, not your opinion of the work. If an agent type is not available, use `general-purpose` and tell it to follow `.claude/agents/<name>.md`.
5. **Judge.** Give all findings to `finding-judge` in one message. Do not fix anything before it answers.
6. **Act on the results.**

   | Result | Action |
   |---|---|
   | Fix | Fix it with a test, commit |
   | Note | List it in the PR |
   | Drop | Leave it, and do not add a test for it |
   | Drift: the direction changed | Ask the user and record the answer in `decisions.md` |

   Never edit `decisions.md` just to make drift go away.
7. **Confirm.** After fixes, rerun all three agents on the new commit. Give them the judged findings and the diff of the fixes, and ask them to check only those. Do the same for a reviewer whose findings were all noted or dropped, because the PR gate needs its PASS. Judge new findings as in step 5, then fix and confirm again until all three pass. If the rounds keep finding new problems instead of finishing, stop and fix the cause.
8. **Report** in this format:

   | Review | Verdict | Fixed | Dropped as not relevant | Still open |
   |---|---|---|---|---|
   | Code | | | | |
   | Goal drift | | | | |
   | Tester | | | | |
