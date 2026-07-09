---
date: 2026-07-09
type: workflow
scope: local-install
---

# OV CLI install and service startup

Built the current Rust CLI with `cargo build -p ov_cli` and installed
`target/debug/ov` over the user's normal launcher target:
`/home/adams/miniconda3/envs/openviking/bin/ov`.

The previous binary was backed up under the same directory with a
timestamped `ov.bak.*` name.

Updated `~/.openviking/ov.conf` to enable provider-neutral code intelligence
through Codegraph:

- `code_intelligence.enabled=true`
- `code_intelligence.provider=codegraph`
- `code_intelligence.build_on_add_resource=true`
- `code_intelligence.wait=false`

Started the local service from the current checkout with:

```bash
OPENVIKING_CLI_CONFIG_FILE=$HOME/.openviking/ovcli.conf \
  uv run --extra bot openviking-server \
  --config ~/.openviking/ov.conf \
  --host 127.0.0.1 \
  --port 1933 \
  --bot \
  --with-bot
```

Observed listeners on `127.0.0.1:1933` for OpenViking and `127.0.0.1:18790`
for Vikingbot. `ov chat --message hello --no-format` returned a normal bot
response through the `/bot/v1` proxy. The Feishu channel connected through the
Vikingbot WebSocket long connection.

Known local caveat: the configured embedding endpoint at
`http://127.0.0.1:8001/v1` was unavailable, so background embedding queue
workers logged retryable Jina connection errors. This did not prevent HTTP
server startup, Vikingbot startup, or Codegraph status checks.
