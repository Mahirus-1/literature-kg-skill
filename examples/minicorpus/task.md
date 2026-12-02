# Demo task

Read `primary-material.json` and `secondary-material.json` and build one knowledge graph
that keeps both papers' entities, relations and sources.

Requirements exercised by this demo:

1. Every node and edge must point to a `paper_id` + `paragraph_id` + verbatim quote.
   Paragraph ids come from the material. There are no PDF page numbers in this package,
   so no output may claim one.
2. `Li6PS5Cl` appears in both papers. The two papers used different powders and different
   lots. The graph must keep them as separate instances and record why they were not merged.
3. `EIS` and `XRD` are defined in P1 and used undefined in P2. They should resolve to one
   method node, with `merge_scope=definition_only` and `instance_identity=not_verified`.
4. The same metric appears with different values under different conditions. Values must be
   reported side by side, never averaged into one conclusion.
5. A claim attributed to another work must be marked `cited`, not `direct`.
6. At least three queries must actually run and return evidence; an unanswerable question
   must return "no evidence" rather than a guess.

This corpus is synthetic and is labelled as such in `corpus-manifest.json`.
