# Code Index Lifecycle

## Enablement

V1 uses provider-neutral `code_intelligence.enabled` as the public enablement flag. `codegraph=true` is not a public V1 parameter; `codegraph` appears only as the provider value.

Top-level `add_resource` `wait` retains its existing meaning: wait for normal resource ingestion and semantic/vector queue behavior. Nested `code_intelligence.wait` controls only the code intelligence build, and only when `code_intelligence.enabled=true` and `code_intelligence.build_on_add_resource=true`. If code intelligence is disabled or build-on-add is false, nested `code_intelligence.wait` does not trigger a code index build. Query paths never trigger build or rebuild.

## Workspace Materialization Contract

V1 uses an OV data-dir owned clean source snapshot with full-copy semantics:

```text
<ov-data-dir>/code_indexes/
  <account_id>/
    <resource_id_or_hash>/
      active/
        workspace/
        .codegraph/
      builds/
      metadata.json
      build.lock
```

- Snapshot contents come from imported resource materialized contents, not the user source checkout or temporary upload path.
- `ResourceSnapshotBuilder` or an equivalent boundary enumerates the resource tree, filters OV/generated/provider metadata, copies bytes, and emits a source manifest.
- `source_fingerprint` is the stable hash of the filtered manifest.
- Reflink/copy-on-write may be an internal optimization only; the external contract remains full-copy snapshot semantics.
- Builds complete in a staging directory such as `builds/<build_id>/workspace`; `active/` is updated only by atomic rename/swap after probe, index build, path mapping sanity check, and metadata validation all pass.
- `metadata.json` is written by temp file plus flush/fsync best effort plus atomic rename. `build.lock` is a per-resource lock; a second build must not write concurrently and may only report current `building` status or wait according to explicit wait policy.

## State Transitions

Allowed states:

```text
missing -> building -> ready
missing -> building -> failed
missing -> incompatible
ready -> stale
ready -> building -> ready
ready -> building -> failed
stale -> building -> ready
stale -> building -> failed
failed -> building -> ready
failed -> building -> failed
incompatible -> building -> ready
incompatible -> building -> incompatible
building -> failed
building -> incompatible
```

Failed or incompatible builds must write terminal metadata and must not leave partially built indexes marked `ready`. Repeated `add_resource` may reuse a `ready` active index only when `source_fingerprint` is unchanged. If the fingerprint or resource revision changes, the index is first marked `stale` and lifecycle work may then build again.

## Query Interaction

Queries may read `ready` indexes. Queries must not start a build. `building`, `failed`, `incompatible`, and `stale` return status/fallback metadata to the caller.

V1 stale behavior is conservative: warn and fall back. V1 does not return stale-but-labeled code evidence.

## Cleanup

V1 implementation should at least avoid orphaning unbounded temporary build directories. Full quota, GC, and migration policy can be later work but must not be made impossible by metadata layout.
