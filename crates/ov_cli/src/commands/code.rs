use crate::CodeCommands;
use crate::client::HttpClient;
use crate::error::Result;
use crate::output::{OutputFormat, output_success};
use serde_json::{Map, Value};

pub async fn run(
    client: &HttpClient,
    action: CodeCommands,
    output_format: OutputFormat,
    compact: bool,
) -> Result<()> {
    let response = match action {
        CodeCommands::Status { resource_uri } => client.code_status(&resource_uri).await?,
        CodeCommands::Symbols {
            resource_uri,
            query,
            kind,
            limit,
            no_snippets,
        } => {
            client
                .code_symbols(&resource_uri, &query, kind.as_deref(), limit, !no_snippets)
                .await?
        }
        CodeCommands::Definition {
            resource_uri,
            symbol,
            kind,
            limit,
            no_snippets,
        } => {
            client
                .code_definition(&resource_uri, &symbol, kind.as_deref(), limit, !no_snippets)
                .await?
        }
        CodeCommands::Callers {
            resource_uri,
            symbol,
            kind,
            limit,
            depth,
            no_snippets,
        } => {
            client
                .code_callers(
                    &resource_uri,
                    &symbol,
                    kind.as_deref(),
                    limit,
                    depth,
                    !no_snippets,
                )
                .await?
        }
        CodeCommands::Callees {
            resource_uri,
            symbol,
            kind,
            limit,
            depth,
            no_snippets,
        } => {
            client
                .code_callees(
                    &resource_uri,
                    &symbol,
                    kind.as_deref(),
                    limit,
                    depth,
                    !no_snippets,
                )
                .await?
        }
        CodeCommands::Impact {
            resource_uri,
            symbol,
            kind,
            limit,
            depth,
            no_snippets,
        } => {
            client
                .code_impact(
                    &resource_uri,
                    &symbol,
                    kind.as_deref(),
                    limit,
                    depth,
                    !no_snippets,
                )
                .await?
        }
    };

    if matches!(output_format, OutputFormat::Json) {
        output_success(&response, output_format, compact);
    } else {
        println!("{}", render_code_result_for_table(&response, compact));
    }
    Ok(())
}

pub(crate) fn render_code_result_for_table(response: &Value, compact: bool) -> String {
    let mut sections = Vec::new();

    if let Some(summary) = code_summary(response) {
        sections.push(render_section("status", &summary, compact));
    }

    if let Some(fallback) = safe_fallback(response.get("fallback")) {
        sections.push(render_section("fallback", &fallback, compact));
    }

    if let Some(warnings) = warning_rows(response.get("warnings")) {
        sections.push(render_section("warnings", &warnings, compact));
    }

    if let Some(nodes) = safe_node_rows(response.get("nodes")) {
        sections.push(render_section("nodes", &nodes, compact));
    }

    if let Some(edges) = safe_edge_rows(response.get("edges")) {
        sections.push(render_section("edges", &edges, compact));
    }

    let rendered = if sections.is_empty() {
        crate::output::render_table_with_optional_profile(response, compact)
            .unwrap_or_else(|| response.to_string())
    } else {
        sections.join("\n\n")
    };
    crate::output::append_profile_to_rendered(rendered, response)
}

fn code_summary(response: &Value) -> Option<Value> {
    let mut out = Map::new();
    for key in [
        "operation",
        "status",
        "provider",
        "resource_uri",
        "index_status",
        "provider_version",
        "schema_version",
        "node_count",
        "edge_count",
        "filtered_count",
        "built_at",
        "checked_at",
    ] {
        insert_if_present(&mut out, key, response.get(key));
    }
    if let Some(capabilities) = string_list(response.get("capabilities")) {
        out.insert("capabilities".to_string(), Value::String(capabilities));
    }
    (!out.is_empty()).then_some(Value::Object(out))
}

fn safe_fallback(value: Option<&Value>) -> Option<Value> {
    let fallback = value?.as_object()?;
    let mut out = Map::new();
    for key in ["mode", "reason", "operation"] {
        insert_if_present(&mut out, key, fallback.get(key));
    }
    (!out.is_empty()).then_some(Value::Object(out))
}

fn warning_rows(value: Option<&Value>) -> Option<Value> {
    let rows: Vec<Value> = value?
        .as_array()?
        .iter()
        .filter_map(|warning| warning.as_str())
        .map(|warning| {
            let mut row = Map::new();
            row.insert("warning".to_string(), Value::String(warning.to_string()));
            Value::Object(row)
        })
        .collect();
    (!rows.is_empty()).then_some(Value::Array(rows))
}

fn safe_node_rows(value: Option<&Value>) -> Option<Value> {
    let rows: Vec<Value> = value?
        .as_array()?
        .iter()
        .filter_map(|node| node.as_object())
        .map(|node| {
            let mut row = Map::new();
            for key in ["name", "qualified_name", "kind"] {
                insert_if_present(&mut row, key, node.get(key));
            }
            if let Some(location) = node.get("location").and_then(Value::as_object) {
                insert_if_present(&mut row, "uri", location.get("uri"));
                insert_if_present(&mut row, "relative_path", location.get("relative_path"));
                if let Some(line_range) = line_range(location) {
                    row.insert("line_range".to_string(), Value::String(line_range));
                }
            }
            insert_if_present(&mut row, "snippet", node.get("snippet"));
            Value::Object(row)
        })
        .filter(|row| row.as_object().is_some_and(|obj| !obj.is_empty()))
        .collect();
    (!rows.is_empty()).then_some(Value::Array(rows))
}

fn safe_edge_rows(value: Option<&Value>) -> Option<Value> {
    let rows: Vec<Value> = value?
        .as_array()?
        .iter()
        .filter_map(|edge| edge.as_object())
        .map(|edge| {
            let mut row = Map::new();
            if let Some(source) = edge.get("source_qualified_name") {
                row.insert("source".to_string(), source.clone());
            }
            insert_if_present(&mut row, "relationship", edge.get("relationship"));
            if let Some(target) = edge.get("target_qualified_name") {
                row.insert("target".to_string(), target.clone());
            }
            Value::Object(row)
        })
        .filter(|row| row.as_object().is_some_and(|obj| !obj.is_empty()))
        .collect();
    (!rows.is_empty()).then_some(Value::Array(rows))
}

fn render_section(label: &str, value: &Value, compact: bool) -> String {
    let body = crate::output::render_table_with_optional_profile(value, compact)
        .unwrap_or_else(|| value.to_string());
    format!("{label}\n{}", body.trim_end())
}

fn insert_if_present(out: &mut Map<String, Value>, key: &str, value: Option<&Value>) {
    let Some(value) = value else {
        return;
    };
    if value.is_null() {
        return;
    }
    if value.as_array().is_some_and(Vec::is_empty) {
        return;
    }
    if value.as_object().is_some_and(Map::is_empty) {
        return;
    }
    out.insert(key.to_string(), value.clone());
}

fn line_range(location: &Map<String, Value>) -> Option<String> {
    let start = location.get("line_start").and_then(Value::as_u64)?;
    let end = location
        .get("line_end")
        .and_then(Value::as_u64)
        .unwrap_or(start);
    if start == end {
        Some(start.to_string())
    } else {
        Some(format!("{start}-{end}"))
    }
}

fn string_list(value: Option<&Value>) -> Option<String> {
    let items: Vec<&str> = value?
        .as_array()?
        .iter()
        .filter_map(Value::as_str)
        .collect();
    (!items.is_empty()).then(|| items.join(", "))
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    #[test]
    fn code_table_rendering_includes_fallback_warnings_and_safe_evidence() {
        let response = json!({
            "operation": "callers",
            "status": "fallback",
            "provider": "codegraph",
            "resource_uri": "viking://resources/demo",
            "index_status": "failed",
            "node_count": 1,
            "edge_count": 1,
            "filtered_count": 2,
            "fallback": {
                "mode": "search_read",
                "reason": "provider_query_failed",
                "operation": "callers"
            },
            "warnings": [
                "Code graph intelligence is unavailable for this resource; OpenViking search/read fallback is available."
            ],
            "nodes": [
                {
                    "name": "BuildRoadHazardGroundProjectionContext",
                    "qualified_name": "demo.BuildRoadHazardGroundProjectionContext",
                    "kind": "function",
                    "location": {
                        "uri": "viking://resources/demo/src/lib.rs",
                        "relative_path": "src/lib.rs",
                        "line_start": 10,
                        "line_end": 14,
                        "external_user_safe": true
                    },
                    "snippet": "fn BuildRoadHazardGroundProjectionContext() {}",
                    "internal_path": "/home/adams/proj/demo/src/lib.rs"
                }
            ],
            "edges": [
                {
                    "source_qualified_name": "demo.caller",
                    "target_qualified_name": "demo.BuildRoadHazardGroundProjectionContext",
                    "relationship": "calls"
                }
            ],
            "provider_metadata": {
                "depth": 2,
                "stdout": "raw provider stdout",
                "workspace_path": "/tmp/openviking-upload/demo/.codegraph"
            },
            "internal_path": "/home/adams/proj/demo/src/lib.rs"
        });

        let rendered = super::render_code_result_for_table(&response, true);

        assert!(rendered.contains("fallback"));
        assert!(rendered.contains("provider_query_failed"));
        assert!(rendered.contains("Code graph intelligence is unavailable"));
        assert!(rendered.contains("BuildRoadHazardGroundProjectionContext"));
        assert!(rendered.contains("demo.BuildRoadHazardGroundProjectionContext"));
        assert!(rendered.contains("function"));
        assert!(rendered.contains("viking://resources/demo/src/lib.rs"));
        assert!(rendered.contains("src/lib.rs"));
        assert!(rendered.contains("10-14"));
        assert!(rendered.contains("fn BuildRoadHazardGroundProjectionContext() {}"));
        assert!(rendered.contains("demo.caller"));
        assert!(rendered.contains("calls"));

        for forbidden in [
            "internal_path",
            "workspace_path",
            ".codegraph",
            "/home/",
            "/tmp/openviking-upload",
            "stderr",
            "stdout",
            "raw provider stdout",
        ] {
            assert!(
                !rendered.contains(forbidden),
                "table output leaked forbidden marker {forbidden}: {rendered}"
            );
        }
    }
}
