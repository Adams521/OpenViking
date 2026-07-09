---
date: 2026-07-09
topic: xs-perception resource rebuilt with codegraph
scope: resource-ingestion, code-intelligence
---

# xs-perception Resource Rebuild With Codegraph

Rebuilt `viking://resources/xs-perception` from a filtered local staging copy at
`/tmp/xs-perception-viking-import` after removing the prior resource that lacked
codegraph metadata. The rebuild completed with queue status healthy and no queue
errors.

Two local fixes were needed:

- `DirectoryParser` now marks local directories containing code-file extensions
  with `meta["code_index_supported"] = True`.
- `ResourceService` accepts that metadata signal when deciding whether an import
  should run the code-index lifecycle.

The verified codegraph status for `viking://resources/xs-perception` was
`ready`, with the native codegraph workspace reporting 1,506 files, 34,784
nodes, and 92,357 edges. `ov chat --message ...` successfully answered a
RoadHazard symbol query using code intelligence.

During this local test a temporary hash-based embedding server was used on
`127.0.0.1:8001` to unblock indexing throughput. That is suitable only for local
plumbing validation, not semantic-quality evaluation.
