# M7 Demonstrations

Two synthetic corpus demonstrations exercise portability:

- **Policy corpus:** three policies in `examples/demo_policy/`. Brief: `Build a policy assistant that answers employee questions from the supplied policies and cites sources.`
- **Inventory corpus:** inventory records in `examples/demo_inventory/inventory.csv`. Brief: `Build an inventory assistant that answers stock and price questions using the provided table and calculations only when supported.`

## Walkthrough

1. Run `streamlit run app.py`.
2. Upload one example corpus at a time.
3. Enter the brief and profile the corpus.
4. Confirm requirements, review coverage, generate evaluation, and compile.
5. Ask one grounded and one unsupported question; inspect status, citations and tools.
6. Repeat using the other corpus and fresh requirements.

Fixtures are for reproducible walkthroughs, not measured benchmarks. LLM-backed compilation/runtime require configured credentials.
