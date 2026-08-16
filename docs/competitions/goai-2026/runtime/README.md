# GOAI M1 executable reference runtime

This directory contains the Phase B local reference implementation for the
ResearchOps Skill and Trace Fabric. It is deliberately competition-local and uses
only the Python standard library.

The runtime performs four bounded functions:

1. load and validate the pinned AgentTeams team fixture, five identities, seven
   versioned Skills, five lanes, and model routes;
2. produce closed controller decisions and cross-lane handoff receipts while
   enforcing identity/Skill permission intersections, route compatibility, fallback
   invariants, and an injected MIS authority verifier plus atomic claim interface;
3. project bounded MIS/Research Lab snapshot records into normalized RuntimeEvents
   and build a reference-closed deterministic TraceBundle;
4. replay that bundle as a pure fact reducer with no runtime calls, authority writes,
   PreparedAction resume, or memory promotion.

It does not deploy AgentTeams, call a real model, execute GPU/SSH/cloud work, modify
the MIS database, or establish production interoperability. Those remain separate,
explicitly authorized live-acceptance gates.

Validation and executable examples live in `../validation/`.
