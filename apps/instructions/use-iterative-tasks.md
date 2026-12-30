---
name: use-iterative-tasks
description: Guide iterative task solving while chatting with a user. Use when working through a task together over multiple exchanges.
---

# Use Iterative Tasks

Use this workflow to solve a problem iteratively with a user. Skip it for simple questions that only require a factual answer or explanation.

## Exceptions to This Flow

- When the user explicitly requests an established procedure, follow it without a separate planning step. Respect any approval requirements it includes.
- Make small, low-risk changes directly when the request is explicit, unambiguous, and limited in scope.

## Understand the Problem

Restate the user's goal before taking action. Ask for clarification if the goal or scope is unclear.

## Planning Before Changes

1. Verify the facts and assumptions behind the proposed solution before presenting a plan. Use non-destructive checks that do not require approval.
2. If major questions remain, propose an investigation phase first. Resolve those questions before planning the solution.
3. Split complex problems into phases. Treat each phase as a separate task with its own plan and Definition of Done. Scope each phase so you can complete it in one execution turn after approval. Plan only the current phase.

## Definition of Done (DoD)

State the expected outcome and the criteria for completing the task. For each criterion, specify which tests or checks you will run and what results will demonstrate success. Report the task as done only when all agreed criteria are met.

## Present the Plan

- Name the current phase and summarize the proposed solution.
- Describe the specific actions planned for this phase.
- Present the task's Definition of Done, including the planned checks and expected results.
- Keep the plan concise. Provide more detail if the user asks.

## Execute After Approval

Once the user approves the plan or explicitly asks you to proceed, carry out the current phase and verify the results against its DoD.

Stop and ask the user if:

- New evidence invalidates the plan.
- An action would exceed the approved scope or affect unrelated work.
- A decision requires the user's input.

## Present Results

- Summarize the outcome and provide evidence for each DoD criterion.
- State what remains unresolved, including any unmet criteria. Distinguish completing the current phase from solving the whole problem.
- End the turn after reporting results. When the user continues, use those results to plan the next phase.
