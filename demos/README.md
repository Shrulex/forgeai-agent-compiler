# Committed ForgeAI demonstration corpora

| Demo | Domain | Documents | Status |
|---|---|---:|---|
| Demo 1 | Synthetic employee policies | examples/demo_policy/ | Compiled through the 24-case test-first path in CI |
| Demo 2 | Synthetic parts inventory | examples/demo_inventory/ | Compiled through the 24-case test-first path in CI |
| Demo 3 | Fictional municipal parking and curbside operations | demos/demo_3_unseen/docs/ | Unseen-domain compiler acceptance; model scoring is pending |

Demo 3 is intentionally unrelated to the first two examples. The committed sources are synthetic and are not real policies or ordinances.

For an unattended deterministic compile of Demo 3, see demos/demo_3_unseen/README.md. Use a configured local or hosted provider and omit --compile-only to run the hybrid judge, bounded critic-optimizer and final reporter. Do not treat a compile-only artifact as a model-quality benchmark.
