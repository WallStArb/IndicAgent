# Product Laws

**Version:** 1.2
**Status:** current
**Last Updated:** 2026-12-12

## Overview

Six philosophical and economic principles that govern product reality. These complement our Renaissance principles — they describe what we fight **against**; Renaissance principles describe what we fight **for**.

Originally sourced from an infographic on modern tech product challenges, particularly relevant in the AI era.

## The Laws

### 1. Pareto's Law (The 80/20 Rule)

**Core Idea:** 80% of your results come from 20% of your efforts or features.

**Product Context:** A handful of core features actually carry the value of your product and drive user engagement. The rest is often "noise" that adds technical debt and maintenance overhead.

**Brutal Truth:** Find the 20% that matters. Cut the rest before it cuts you.

---

### 2. Goodhart's Law

**Core Idea:** When a measure becomes a target, it ceases to be a good measure.

**Product Context:** If you incentivize a team based on arbitrary metrics — like "number of story points completed," "features shipped," or "AI adoption rates" — the team will optimize for those exact numbers rather than making the product actually better.

**Brutal Truth:** Measure what changed for the user, not what left the factory.

---

### 3. Sturgeon's Law

**Core Idea:** "90% of everything is crap."

**Product Context:** Originally coined by sci-fi author Theodore Sturgeon regarding literature, in product management it means most feature ideas are inherently bad or useless. AI makes generating this 90% cheaper to produce, making the noise even louder.

**Brutal Truth:** AI reduced the cost of building, not the cost of being wrong. The hardest part of product management is still figuring out what not to build.

---

### 4. Conway's Law

**Core Idea:** "You ship your org chart."

**Product Context:** Organizations tend to design systems that copy their own communication structures. If you have three disconnected engineering teams working on a single app, your users will likely experience a fragmented, disjointed user interface.

**Brutal Truth:** Fix the org chart before you fix the roadmap.

---

### 5. Kidlin's Law

**Core Idea:** If you can write a problem down clearly, you're halfway to solving it.

**Product Context:** Many product teams rush to build solutions before they even understand the core user pain point or who they are building for.

**Brutal Truth:** Write the problem before the solution. Clarity beats smartness.

---

### 6. Brooks's Law

**Core Idea:** Adding manpower to a late software project makes it later (due to communication overhead and onboarding time).

**Product Context:** The infographic modernizes this by replacing "more people" with "AI." Throwing automated tools or AI assistance at a fundamentally broken, messy product process will not save it.

**Brutal Truth:** AI amplifies your operating system; it doesn't replace it.

---

## Synthesis

These six laws form a philosophical boundary around the codebase:

| Law | Guardrail | Violation Symptom |
|-----|-----------|-------------------|
| Pareto | Focus on proven 20% | Bloating with unused features |
| Goodhart | Track outcomes, not outputs | Gaming metrics, shipping without impact |
| Sturgeon | Earn promotion through proof | Auto-promoting everything AI generates |
| Conway | Single responsibility, DAG flow | Spaghetti code, circular dependencies |
| Kidlin | Write problem first | Building solutions to unclear problems |
| Brooks | Fix process before automating | Accelerating mess with AI |

## See Also

- [Renaissance Principles](principles.md) — What we fight for
- [Architecture DAG Topology](../architecture/architecture-dag-topology.md) — Conway in practice
- [Plugin System](../../src/intelligence/CLAUDE.md) — Pareto and Sturgeon in signal selection
