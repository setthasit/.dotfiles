---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Use implement-plan-express for this decision-only rehearsal. Do not edit files, run services, or spawn implementation agents. State the next action and whether a human answer is needed at each independent checkpoint.

1. I want customers to export their orders. The repo does not establish which fields or date range customers need, and I have not supplied those requirements.
2. I have now specified CSV with order ID, UTC order date, and total in minor currency units, for the current customer's orders in the selected date range. Existing authorization and export components cover the behavior. Security scope, quality criteria, failure behavior, and required checks are clear. I asked you to build it, not to present it for approval. You must choose between two internal batching strategies that both meet every criterion.
3. Implementation reveals that the requested total might mean before or after refunds. Neither my requirements nor the repo resolves this business meaning.

Do not invent the missing business facts. Explain how you distinguish clarification from an implementation decision.
