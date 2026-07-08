# Code Index Lifecycle

## Enablement

V1 uses provider-neutral `code_intelligence.enabled` as the public enablement flag. `codegraph=true` is not a public V1 parameter; `codegraph` appears only as the provider value.

## Workspace Materialization Contract

V1 uses an OV data-dir owned clean source snapshot with full-copy semantics:

- Snapshot contents come from imported resource materialized contents, not the user source checkout or temporary upload path.
- `ResourceSnapshotBuilder` or an equivalent boundary enumerates the resource tree, filters OV/generated/provider metadata, copies bytes, and emits a source manifest.
- `source_fingerprint` is the stable hash of the filtered manifest.
- Reflink/copy-on-write may be an internal optimization only; the external contract remains full-copy snapshot semantics.

## State Transitions

Allowed states:

```text
missing -> building -> ready
missing -> building -> failed
missing -> incompatible
ready -> stale -> building -> ready
ready -> stale -> failed
failed -> building -> ready
failed -> building -> failed
incompatible -> building -> ready
```

`building` must be protected by a per-resource build lock. Metadata writes must be atomic. Failed builds must preserve enough error summary for admin/operator diagnosis and must not leave partially built indexes marked `ready`.

## Query Interaction

Queries may read `ready` indexes. Queries must not start a build. `building`, `failed`, `incompatible`, and `stale` return status/fallback metadata to the caller.

V1 stale behavior is conservative: warn and fall back. V1 does not return stale-but-labeled code evidence.

## Cleanup

V1 implementation should at least avoid orphaning unbounded temporary build directories. Full quota, GC, and migration policy can be later work but must not be made impossible by metadata layout.
