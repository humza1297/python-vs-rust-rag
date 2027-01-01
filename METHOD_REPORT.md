# How well does this way of working do?

Claude does the research, tests and code. Rules, automatic checks and review agents are there to catch its mistakes, and the user decides. This report shows what they caught, what they missed, and where they cost more than they helped. It is updated in every milestone.

**So far:** the automatic checks caught clear mistakes cheaply. The review agents found real problems that nothing else did, but only became efficient once they knew what the project is about. The user caught the biggest problem of all: too much reviewing.

| Word | Meaning |
|---|---|
| Hook | A small program that runs before Claude acts and can block it |
| Review agent | A separate Claude with one job, such as finding bugs or testing |
| Finding | A problem that a review agent reports |

## M0: Project setup

**Model:** Claude Opus 5.6, according to the commit records. The user moved from Opus 5.5 to 5.6 around this restart. The two did not do the same work, so this report cannot compare them fairly.

**Result:** merged on 2026-12-30. All 13 checks passed on Linux and Windows.

| Caught by | What happened |
|---|---|
| Lint and types | The package check, part of the same set of checks, found an old package with a known flaw and no fix. Nothing used it, so it was removed (D-053). We kept no count of ordinary style and type errors |
| Tests | The last version passed all 164 tests. 153 of them cover the guardrails themselves, and 11 covered the old code that M1 deleted. Every fixed bug got one |
| Hooks | The secret scan refused a made-up private key in a test file, even in older commits. It was removed before anything was published (D-051) |
| GitHub | Its Windows check failed because a tool was missing there, which no check on the laptop could show. It also blocked a test pull request with an unsafe package on both systems |
| Review agents | The first full review reported 14 findings, and 8 mattered. One was that API keys in Colab notebooks were not found (D-056). Later rounds showed that merely talking about the approval phrase counted as approval (D-060) |
| Claude | It noticed that a commit had been made while 9 tests were failing because memory ran out. They passed when run again |
| User | Asked why 14 test reviews were needed. That led to the rule that every review must fit this project (D-044). Also corrected a limit on review rounds that Claude had made up (D-057) |
| Slipped through | The merge published the user's full name, taken from their public GitHub profile (D-062). Once, a commit was refused but Claude's next command still pushed the branch. It held nothing new and was deleted at once |
| Cost more than it helped | 14 test reviews before any code. Many findings did not matter here, such as checks for social security numbers, and that work was thrown away (D-045, D-049). The guardrails' own tests also take about 24 minutes on the laptop, so they no longer run on every commit (D-050) |

### Do the review agents work?
The user asked for a trial with problems hidden in a temporary copy (D-063).

| Agent | Problems meant for it | Found |
|---|---|---|
| `code-reviewer` | 2 | 2 |
| `tester` | 2 | 2 |
| `goal-drift-reviewer` | 2 | 2 |
| `test-reviewer` | 2 | 2, plus 6 real gaps nobody had planted |
| `finding-judge` | 5 findings to judge | 5 judged correctly |

There were no false alarms. This was one run on about 100 lines of code, so it does not prove that they catch everything in a larger change.

## M1: Clean slate and new research

**Model:** Claude Opus 5.6.

**Result:** the old project is gone and the research report is written. All 164 tests pass on the laptop: 153 for the guardrails and 11 new ones.

| Caught by | What happened |
|---|---|
| Lint and types | Nothing so far beyond what the edit hook reports straight away. We keep no count of that |
| Tests | All 11 new tests failed first, as they should. They then caught a table in the research report that mixed a company claim with our own guess. The guardrails' own tests, rerun after the clean-up, showed that two of them relied on a package the clean-up had removed. The lock check they cover was fine. Both tests were fixed |
| Hooks | The acceptance hook did not count a message without the exact phrase, so the user explained M1 again. Another hook refused the clean-up commit until the changed tests had been reviewed |
| GitHub | Nothing yet: its checks first run when the pull request opens |
| Review agents | `test-reviewer` found that the new tests would have blocked normal work in M2, such as using FastAPI. 4 of its 9 findings mattered and were fixed in one round, against 14 rounds in M0. A separate agent then opened all 19 sources of the research report. No number was copied wrongly, but 6 claims left out an important condition or went too far. It also found that Claude's own estimate used half the right document size, and that two verdicts did not follow from the calculation. A second agent checked the corrected text and found 6 more passages to correct, such as a blog's speed that looks impossible on the server it names. No verdict changed. The final review then reported 10 findings, and 3 separate problems mattered. The main one, from `code-reviewer`: the verdicts for 10 and 100 people rested on a calculation for one person. Redoing it changed one verdict from "Unlikely" to "Uncertain". For the extended report, the source check found that the estimate for adding documents left out finding the changed files. Adding that step changed two verdicts from "Very unlikely" to "Unlikely". Its final review reported 8 more problems, and 5 mattered. Among them were a shortcut that Claude had added against an agreed decision, and a decision credited to the user that was partly Claude's |
| Claude | It timed a small search during the research, then noticed that M1 leaves out our own measurements. The result was not used |
| User | Decided that this report covers every milestone, and that "20% faster" means 20% less waiting (D-065, D-076). When the first version of M1 was finished and had passed every review, the user noticed that it only covered answering questions. A real system also takes in new documents, shows its answers and has to cope with a failing model. M1 was extended (D-086, D-087) |
| Slipped through | The clean-up was committed with those two guardrail tests broken. The commit check skips the slow guardrail tests (D-050), so nothing said so at the time. They were found the same night, before anything was pushed. No review agent noticed that the plan left out half of a real RAG system, because they check the work against the written goal, and the goal had the same gap |
| Cost more than it helped | Deleting three old test files, which M1 requires, needed another test review before the commit. It took under a minute and found nothing. The guardrails' own tests are still slow: about 27 minutes in two halves. Four at a time was too much for the laptop, and that run was stopped when memory ran out. A later run was stopped too, with one test at a time, and its last 2 tests were run separately. The user had to explain M1 four times in all, because the requirements grew and because Claude asked again when a part was missing |
