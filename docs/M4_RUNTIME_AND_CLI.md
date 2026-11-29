# M4 — Generic Runtime and CLI

M4 loads any versioned M3 AgentSpec and executes it against an ingested document folder.

## Runtime

- src/runtime.py loads an AgentSpec from an instance or JSON artifact.
- It retrieves the configured top-k chunks from the M1 hybrid retriever.
- It passes the system prompt, exact retrieved evidence, and only the agent's enabled tool schemas to the provider-neutral LLM gateway.
- Model output is parsed into a strict response contract. ANSWERED requires at least one citation whose quote is an exact substring of a retrieved chunk with the same document ID.
- Invalid JSON, unsupported evidence, unenabled tools, invalid arguments, and fabricated citations fail closed to UNSUPPORTED.
- The tool executor checks the generated agent's allow-list and the registered tool schema. CSV paths are resolved under the uploaded documents root before execution.
- Tool results are sent back for one final model response. Further tool calls in the final response are rejected.

## CLI

One-shot question:

    python cli.py chat --agent artifacts/agent_v0.json --documents demos/sample/docs --question "What does the policy require?"

Interactive session:

    python cli.py chat --agent artifacts/agent_v0.json --documents demos/sample/docs

For offline retrieval without FastEmbed model downloads, use --no-dense to enable the BM25 lexical branch. Chat logs, structured citations, token counts, and latency are persisted in SQLite.

## Acceptance coverage

- Exact-quote citation verification and fabricated citation refusal.
- Tool allow-list and argument-schema enforcement.
- CSV document-root path confinement.
- Three-turn CLI chat with response/citation/latency persistence in SQLite (chat_logs).
