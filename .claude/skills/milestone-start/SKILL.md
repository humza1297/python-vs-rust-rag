---
name: milestone-start
description: Use when a milestone is about to start in this project, when its requirements are being written or changed, or when a hook says that a milestone is not accepted or its tests are not reviewed.
---

# Starting a milestone

No code before step 6. Hooks enforce steps 4 and 6.

1. **Ask.** Use `align-questions` until nothing unknown would change what you build.
2. **Write `milestones/M<n>.md`** on a new branch such as `feat/m1-research`. Copy the layout of `milestones/M0.md`: purpose, status, numbered requirements each with a proof, and "Not included". A proof is `Test`, or `Manual:` with steps someone else could repeat.
3. **Restate it** with `in-your-own-words`.
4. **Ask the user to accept it.** They type "Accept milestone <n>" and say in their own words what it is for, what it adds and what it leaves out.
   - "Approved" or "good to go" is not enough.
   - The hook records the phrase. You judge whether the explanation shows real understanding. If a part is missing or wrong, explain that part and ask again. Do not fill it in for them.
   - Log the acceptance in `decisions.md` in the user's words, without personal details.
   - Changing a requirement cancels the acceptance.
5. **Write the tests first.** Mark each one with `@pytest.mark.requirement("M<n>-R<k>")`, list the IDs in `tests/pending.txt`, and watch them fail. Test only what could go wrong in this project: see "What this project handles" in `CLAUDE.md`.
6. **Have the tests reviewed.** Run `test-reviewer`, then `finding-judge` on what it found. Fix what matters and have the fixes checked once. If something important is still open, ask the user. Any change to the tests or the milestone file needs a new `Verdict: PASS`.
7. **Build** one checkpoint at a time. Remove each ID from `tests/pending.txt` when its tests pass, and run `checkpoint-review` after each checkpoint.
8. **Open the pull request** once `checkpoint-review` has passed on the final commit. The user merges it.
