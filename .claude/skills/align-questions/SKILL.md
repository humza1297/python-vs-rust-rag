---
name: align-questions
description: Use when starting a milestone or feature in this project, when a request is vague or could be read more than one way, when a change of direction is being considered, or when the user says "ask me questions".
---

# Align questions

Ask until you and the user have the same understanding of the work. Asking many questions is welcome here.

1. **Look first.** Read `CLAUDE.md`, `decisions.md` and the relevant code. Do not ask what they already answer.
2. **Cover every area** that applies:

   | Area | Find out |
   |---|---|
   | Goal | Why this is wanted, and what it will be used for |
   | Scope | What is in, and what is out |
   | Done | What result proves it works |
   | Behaviour | Inputs, outputs, edge cases, failures |
   | Limits | Hardware, time, cost, tools, privacy |
   | Trade-offs | What wins when speed, accuracy, security and simplicity conflict |
   | Assumptions | Everything you would otherwise guess |

3. **Ask in rounds**, most important first, grouped by area and numbered so the user can reply "1 yes, 2 B".
   - Write each question so it makes sense alone, in plain words.
   - Give options and your recommendation where you can.
4. **Follow up** on answers that are unclear, that conflict, or that raise something new. Stop when no open question would change what you build.
5. **Record** each answer that settles something in `decisions.md`.
6. **Confirm** with the `in-your-own-words` skill before building.

If the user says to stop asking, list your remaining assumptions, record them as Default in `decisions.md`, and go on.
