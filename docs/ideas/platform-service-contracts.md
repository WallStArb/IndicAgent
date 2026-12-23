# Platform service contracts (research to portfolio, risk and trading)

Status: idea, 2026-12-23. Owner direction: the research (quant) services will share books and results with portfolio, risk, trading and other services; build toward a platform with microservices, API-first and AI-native design; think hard before building. First consumer of this note: todo 825 (book card).

## Already in place or decided (owner 2026-12-23: these concepts exist; build on them)

Services run as discrete processes over a shared bus when needed: Redpanda (deployed, `production/docker-compose.yml`), with Redis or DragonflyDB as the shared cache. Neither cache is deployed today, and `stream_keys.py` has no portfolio, risk or order topics. The DAG invariants in `CLAUDE.md` already hold the rules: topics are the only coupling, compute never writes its own output, one writer per record, and Kafka is transport, not the state store. A cache holds current state that can be rebuilt; the database is the record. Add the cache when a consumer needs low-latency current state.

## Lead recommendation (not yet designed or reviewed)

1. Contract first, services later. Define versioned schemas for what crosses a boundary (frozen book, target positions, orders and fills, risk limits) before any consumer is built. Split a service out only when it has a real consumer or its own failure or scaling needs.
2. Two ways across a boundary. Events on Kafka topics (keys from `stream_keys.py`) for things that happened, such as a book frozen or positions published. A read API for questions. A change is requested only from the service that owns the record. No service reads another service's tables.
3. One owner and one writer per record. Research owns books and recipes, portfolio owns holdings and sizing, risk owns limits and halts, trading owns orders and fills.
4. Every message carries book, recipe version and as-of time, so an order traces back to the test that justified it. Schema changes are additive or get a new version.
5. AI-native means agents use the same typed, self-describing contracts as services. They read and propose; they do not change status, limits or capital (the registry rule already bars an LLM override).
6. Failure is explicit: stale or missing positions halt trading for that book, never reuse the last value silently.

## Open questions

- Where the schemas live so that Ring 0 stays free of domain terms.
- How `book_position` changes under rule 2: the adopted design names a table; consumers should see a contract over it.
- Authentication and per-consumer access, given that a recipe is the edge.
- What the existing FastAPI (`src/api/`) becomes.

## Trigger

Design before the first book freezes (with todo 825); build with the forward runner (phase 188) and the order, portfolio and execution arms.
