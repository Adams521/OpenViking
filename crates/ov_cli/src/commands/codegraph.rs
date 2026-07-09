use std::{
    env, fs,
    io::{self, Write},
    path::{Path, PathBuf},
    process::Command,
};

use serde::Deserialize;
use serde_json::json;

use crate::{
    CodegraphCommands,
    error::{Error, Result},
    output::{OutputFormat, output_success},
};

const OPENVIKING_CONFIG_ENV: &str = "OPENVIKING_CONFIG_FILE";
const READONLY_NATIVE_COMMANDS: &[&str] = &[
    "status", "query", "files", "callers", "callees", "impact", "node", "explore",
];
const MUTATING_OR_OPERATIONAL_COMMANDS: &[&str] = &[
    "init",
    "index",
    "sync",
    "uninit",
    "unlock",
    "upgrade",
    "daemon",
    "daemons",
    "install",
    "uninstall",
    "telemetry",
    "affected",
];

#[derive(Debug, Deserialize)]
struct OvConfig {
    storage: Option<OvStorageConfig>,
    default_account: Option<String>,
    #[allow(dead_code)]
    default_user: Option<String>,
    #[allow(dead_code)]
    default_agent: Option<String>,
}

#[derive(Debug, Deserialize)]
struct OvStorageConfig {
    workspace: Option<String>,
}

#[derive(Debug, Deserialize)]
struct CodegraphMetadata {
    resource_uri: String,
    #[serde(default = "default_account")]
    account_id: String,
    status: String,
    source_fingerprint: Option<String>,
    workspace_path: Option<String>,
    index_path: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct ResolvedCodegraphWorkspace {
    pub(crate) resource_uri: String,
    pub(crate) account_id: String,
    pub(crate) status: String,
    pub(crate) workspace_path: PathBuf,
    pub(crate) index_path: PathBuf,
}

#[derive(Debug, Clone)]
pub(crate) struct CodegraphResolver {
    account_id: String,
    code_index_root: PathBuf,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct NativeProcessOutput {
    pub(crate) exit_code: i32,
    pub(crate) stdout: Vec<u8>,
    pub(crate) stderr: Vec<u8>,
}

pub(crate) trait NativeRunner {
    fn run(&mut self, program: &str, args: &[String]) -> io::Result<NativeProcessOutput>;
}

struct SystemNativeRunner;

impl NativeRunner for SystemNativeRunner {
    fn run(&mut self, program: &str, args: &[String]) -> io::Result<NativeProcessOutput> {
        let output = Command::new(program).args(args).output()?;
        Ok(NativeProcessOutput {
            exit_code: output.status.code().unwrap_or(1),
            stdout: output.stdout,
            stderr: output.stderr,
        })
    }
}

pub async fn run(
    action: CodegraphCommands,
    account_override: Option<&str>,
    output_format: OutputFormat,
    compact: bool,
) -> Result<()> {
    match action {
        CodegraphCommands::Workspace { resource_uri } => {
            let resolver = CodegraphResolver::from_default_locations(account_override)?;
            let resolved = resolver.resolve_workspace(&resource_uri)?;
            print_workspace(&resolved, output_format, compact);
            Ok(())
        }
        CodegraphCommands::Exec {
            resource_uri,
            native_args,
        } => {
            let resolver = CodegraphResolver::from_default_locations(account_override)?;
            let resolved = resolver.resolve_workspace(&resource_uri)?;
            let mut runner = SystemNativeRunner;
            let mut stdout = io::stdout();
            let mut stderr = io::stderr();
            let exit_code = execute_native_with_runner(
                &mut runner,
                &native_args,
                &resolved.workspace_path,
                &mut stdout,
                &mut stderr,
            )?;
            if exit_code != 0 {
                std::process::exit(exit_code);
            }
            Ok(())
        }
    }
}

impl CodegraphResolver {
    fn from_default_locations(account_override: Option<&str>) -> Result<Self> {
        let config_path = resolve_ov_config_path()?;
        Self::from_config_path(&config_path, account_override)
    }

    pub(crate) fn from_config_path(path: &Path, account_override: Option<&str>) -> Result<Self> {
        let raw = fs::read_to_string(path).map_err(|err| {
            codegraph_error(format!(
                "failed to read ov.conf at {}: {err}",
                path.display()
            ))
        })?;
        let expanded = expand_env_vars(&raw);
        let config: OvConfig = serde_json::from_str(&expanded).map_err(|err| {
            codegraph_error(format!(
                "failed to parse ov.conf at {} as JSON: {err}",
                path.display()
            ))
        })?;
        let workspace = config
            .storage
            .and_then(|storage| storage.workspace)
            .and_then(non_empty_string)
            .ok_or_else(|| codegraph_error("ov.conf missing storage.workspace"))?;
        let account_id = account_override
            .and_then(non_empty_str)
            .map(ToString::to_string)
            .or_else(|| config.default_account.and_then(non_empty_string))
            .unwrap_or_else(default_account);
        Ok(Self {
            account_id,
            code_index_root: expand_tilde(&workspace).join("code_indexes"),
        })
    }

    pub(crate) fn resolve_workspace(
        &self,
        resource_uri: &str,
    ) -> Result<ResolvedCodegraphWorkspace> {
        let code_index_root = self.code_index_root.canonicalize().map_err(|err| {
            codegraph_error(format!(
                "code index root is unavailable at {}: {err}",
                self.code_index_root.display()
            ))
        })?;
        if !code_index_root.is_dir() {
            return Err(codegraph_error(format!(
                "code index root is not a directory: {}",
                code_index_root.display()
            )));
        }

        let mut first_malformed: Option<String> = None;
        for metadata_path in metadata_files_under(&code_index_root)? {
            let raw = fs::read_to_string(&metadata_path).map_err(|err| {
                codegraph_error(format!(
                    "failed to read metadata.json at {}: {err}",
                    metadata_path.display()
                ))
            })?;
            let metadata: CodegraphMetadata = match serde_json::from_str(&raw) {
                Ok(metadata) => metadata,
                Err(err) => {
                    if first_malformed.is_none() {
                        first_malformed = Some(format!("{}: {err}", metadata_path.display()));
                    }
                    continue;
                }
            };

            if metadata.resource_uri == resource_uri && metadata.account_id == self.account_id {
                return validate_ready_metadata(&code_index_root, &metadata_path, metadata);
            }
        }

        if let Some(message) = first_malformed {
            return Err(codegraph_error(format!(
                "malformed metadata.json: {message}"
            )));
        }

        Err(codegraph_error(format!(
            "no code index metadata found for resource_uri={resource_uri} account_id={}",
            self.account_id
        )))
    }
}

pub(crate) fn validate_readonly_native_args(args: &[String]) -> Result<&str> {
    if args.iter().any(|arg| is_forbidden_path_flag(arg)) {
        return Err(codegraph_error(
            "caller-supplied -p/--path is not allowed; OpenViking injects the managed workspace",
        ));
    }

    let command = args
        .first()
        .and_then(|arg| non_empty_str(arg))
        .ok_or_else(|| codegraph_error("missing native Codegraph command after --"))?;
    if READONLY_NATIVE_COMMANDS.contains(&command) {
        return Ok(command);
    }
    if MUTATING_OR_OPERATIONAL_COMMANDS.contains(&command) {
        return Err(codegraph_error(format!(
            "native Codegraph command '{command}' is not readonly"
        )));
    }
    Err(codegraph_error(format!(
        "native Codegraph command '{command}' is not in the readonly allowlist"
    )))
}

pub(crate) fn build_codegraph_native_args(
    native_args: &[String],
    workspace_path: &Path,
) -> Result<Vec<String>> {
    let command = validate_readonly_native_args(native_args)?.to_string();
    let workspace = workspace_path.to_string_lossy().to_string();
    let rest = &native_args[1..];

    if command == "status" {
        let mut args = Vec::with_capacity(native_args.len() + 1);
        args.push(command);
        args.push(workspace);
        args.extend(rest.iter().cloned());
        return Ok(args);
    }

    let mut args = Vec::with_capacity(native_args.len() + 2);
    args.push(command);
    if let Some(separator) = rest.iter().position(|arg| arg == "--") {
        args.extend(rest[..separator].iter().cloned());
        args.push("-p".to_string());
        args.push(workspace);
        args.extend(rest[separator..].iter().cloned());
    } else {
        args.extend(rest.iter().cloned());
        args.push("-p".to_string());
        args.push(workspace);
    }
    Ok(args)
}

pub(crate) fn execute_native_with_runner<W, E>(
    runner: &mut dyn NativeRunner,
    native_args: &[String],
    workspace_path: &Path,
    stdout: &mut W,
    stderr: &mut E,
) -> Result<i32>
where
    W: Write,
    E: Write,
{
    let args = build_codegraph_native_args(native_args, workspace_path)?;
    let output = runner.run("codegraph", &args)?;
    stdout.write_all(&output.stdout)?;
    stderr.write_all(&output.stderr)?;
    Ok(output.exit_code)
}

fn validate_ready_metadata(
    code_index_root: &Path,
    metadata_path: &Path,
    metadata: CodegraphMetadata,
) -> Result<ResolvedCodegraphWorkspace> {
    if metadata.status != "ready" {
        return Err(codegraph_error(format!(
            "code index is not ready for resource_uri={} account_id={} status={}",
            metadata.resource_uri, metadata.account_id, metadata.status
        )));
    }
    if metadata
        .source_fingerprint
        .as_deref()
        .is_none_or(|value| value.trim().is_empty())
    {
        return Err(codegraph_error(
            "ready metadata is missing source_fingerprint evidence",
        ));
    }

    let metadata_path = metadata_path.canonicalize().map_err(|err| {
        codegraph_error(format!(
            "metadata path is invalid at {}: {err}",
            metadata_path.display()
        ))
    })?;
    if !metadata_path.starts_with(code_index_root) {
        return Err(codegraph_error("metadata path is outside code_indexes"));
    }
    let resource_root = metadata_path
        .parent()
        .ok_or_else(|| codegraph_error("metadata path has no resource root"))?;
    if !resource_root.starts_with(code_index_root) {
        return Err(codegraph_error("resource root is outside code_indexes"));
    }
    let expected_workspace = resource_root.join("active").join("workspace");
    let expected_workspace = expected_workspace.canonicalize().map_err(|err| {
        codegraph_error(format!(
            "managed active workspace is unavailable at {}: {err}",
            expected_workspace.display()
        ))
    })?;
    if !(expected_workspace.starts_with(resource_root)
        && expected_workspace.starts_with(code_index_root))
    {
        return Err(codegraph_error(format!(
            "managed active workspace escapes code_indexes: {}",
            expected_workspace.display()
        )));
    }
    let workspace_path =
        canonical_metadata_path(metadata.workspace_path.as_deref(), "workspace_path")?;
    if workspace_path != expected_workspace {
        return Err(codegraph_error(format!(
            "metadata workspace_path is not the OV-managed active workspace: {}",
            workspace_path.display()
        )));
    }
    if !(workspace_path.starts_with(resource_root) && workspace_path.starts_with(code_index_root)) {
        return Err(codegraph_error(format!(
            "metadata workspace_path escapes code_indexes: {}",
            workspace_path.display()
        )));
    }
    if !workspace_path.is_dir() {
        return Err(codegraph_error(format!(
            "managed workspace is not a directory: {}",
            workspace_path.display()
        )));
    }

    let codegraph_dir = workspace_path.join(".codegraph");
    let codegraph_dir = codegraph_dir.canonicalize().map_err(|err| {
        codegraph_error(format!(
            "missing .codegraph evidence under managed workspace {}: {err}",
            workspace_path.display()
        ))
    })?;
    if codegraph_dir == workspace_path || !codegraph_dir.starts_with(&workspace_path) {
        return Err(codegraph_error(format!(
            ".codegraph evidence escapes managed workspace: {}",
            codegraph_dir.display()
        )));
    }
    if !codegraph_dir.is_dir() {
        return Err(codegraph_error(format!(
            ".codegraph evidence is not a directory: {}",
            codegraph_dir.display()
        )));
    }
    let index_path = canonical_metadata_path(metadata.index_path.as_deref(), "index_path")?;
    if !(index_path == codegraph_dir || index_path.starts_with(&codegraph_dir)) {
        return Err(codegraph_error(format!(
            "metadata index_path is outside managed .codegraph: {}",
            index_path.display()
        )));
    }

    Ok(ResolvedCodegraphWorkspace {
        resource_uri: metadata.resource_uri,
        account_id: metadata.account_id,
        status: metadata.status,
        workspace_path,
        index_path,
    })
}

fn canonical_metadata_path(value: Option<&str>, field: &str) -> Result<PathBuf> {
    let value = value
        .and_then(non_empty_str)
        .ok_or_else(|| codegraph_error(format!("ready metadata missing {field}")))?;
    expand_tilde(value).canonicalize().map_err(|err| {
        codegraph_error(format!(
            "metadata {field} is not a valid existing path: {value}: {err}"
        ))
    })
}

fn metadata_files_under(root: &Path) -> Result<Vec<PathBuf>> {
    let mut files = Vec::new();
    let mut stack = vec![root.to_path_buf()];
    while let Some(dir) = stack.pop() {
        for entry in fs::read_dir(&dir).map_err(|err| {
            codegraph_error(format!(
                "failed to scan code index directory {}: {err}",
                dir.display()
            ))
        })? {
            let entry = entry.map_err(|err| {
                codegraph_error(format!(
                    "failed to scan code index directory {}: {err}",
                    dir.display()
                ))
            })?;
            let file_type = entry.file_type().map_err(|err| {
                codegraph_error(format!(
                    "failed to inspect code index path {}: {err}",
                    entry.path().display()
                ))
            })?;
            if file_type.is_dir() {
                stack.push(entry.path());
            } else if file_type.is_file() && entry.file_name().to_string_lossy() == "metadata.json"
            {
                files.push(entry.path());
            }
        }
    }
    files.sort();
    Ok(files)
}

fn print_workspace(
    resolved: &ResolvedCodegraphWorkspace,
    output_format: OutputFormat,
    compact: bool,
) {
    let payload = json!({
        "resource_uri": &resolved.resource_uri,
        "account_id": &resolved.account_id,
        "status": &resolved.status,
        "workspace_path": resolved.workspace_path.display().to_string(),
        "index_path": resolved.index_path.display().to_string(),
    });
    output_success(&payload, output_format, compact);
}

fn resolve_ov_config_path() -> Result<PathBuf> {
    if let Some(value) = env::var_os(OPENVIKING_CONFIG_ENV).filter(|value| !value.is_empty()) {
        let path = expand_tilde_os(&value);
        if path.exists() {
            return Ok(path);
        }
        return Err(codegraph_error(format!(
            "{OPENVIKING_CONFIG_ENV} points to a missing ov.conf: {}",
            path.display()
        )));
    }

    if let Some(home) = dirs::home_dir() {
        let path = home.join(".openviking").join("ov.conf");
        if path.exists() {
            return Ok(path);
        }
    }

    let system_path = PathBuf::from("/etc/openviking/ov.conf");
    if system_path.exists() {
        return Ok(system_path);
    }

    Err(codegraph_error(
        "OpenViking ov.conf not found; create ~/.openviking/ov.conf or set OPENVIKING_CONFIG_FILE",
    ))
}

fn expand_tilde_os(value: &std::ffi::OsStr) -> PathBuf {
    expand_tilde(&value.to_string_lossy())
}

fn expand_tilde(value: &str) -> PathBuf {
    if value == "~"
        && let Some(home) = dirs::home_dir()
    {
        return home;
    }
    if let Some(rest) = value.strip_prefix("~/")
        && let Some(home) = dirs::home_dir()
    {
        return home.join(rest);
    }
    PathBuf::from(value)
}

fn expand_env_vars(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len());
    let mut chars = raw.chars().peekable();
    while let Some(ch) = chars.next() {
        if ch != '$' {
            out.push(ch);
            continue;
        }
        if chars.peek() == Some(&'{') {
            chars.next();
            let mut name = String::new();
            for next in chars.by_ref() {
                if next == '}' {
                    break;
                }
                name.push(next);
            }
            if name.is_empty() {
                out.push_str("${}");
            } else if let Ok(value) = env::var(&name) {
                out.push_str(&value);
            } else {
                out.push_str("${");
                out.push_str(&name);
                out.push('}');
            }
            continue;
        }
        let mut name = String::new();
        while let Some(next) = chars.peek().copied() {
            if next.is_ascii_alphanumeric() || next == '_' {
                name.push(next);
                chars.next();
            } else {
                break;
            }
        }
        if name.is_empty() {
            out.push('$');
        } else if let Ok(value) = env::var(&name) {
            out.push_str(&value);
        } else {
            out.push('$');
            out.push_str(&name);
        }
    }
    out
}

fn is_forbidden_path_flag(arg: &str) -> bool {
    arg == "--path" || arg.starts_with("--path=") || arg == "-p" || arg.starts_with("-p")
}

fn non_empty_string(value: String) -> Option<String> {
    (!value.trim().is_empty()).then_some(value)
}

fn non_empty_str(value: &str) -> Option<&str> {
    (!value.trim().is_empty()).then_some(value)
}

fn default_account() -> String {
    "default".to_string()
}

fn codegraph_error(message: impl Into<String>) -> Error {
    Error::Config(format!("Codegraph native CLI: {}", message.into()))
}

#[cfg(test)]
mod tests {
    use std::cell::RefCell;
    use std::path::{Path, PathBuf};

    use super::{
        CodegraphResolver, NativeProcessOutput, NativeRunner, build_codegraph_native_args,
        execute_native_with_runner, validate_readonly_native_args,
    };

    const RESOURCE_URI: &str = "viking://resources/demo";

    struct FakeRunner {
        calls: RefCell<Vec<(String, Vec<String>)>>,
        output: NativeProcessOutput,
    }

    impl NativeRunner for FakeRunner {
        fn run(&mut self, program: &str, args: &[String]) -> std::io::Result<NativeProcessOutput> {
            self.calls
                .borrow_mut()
                .push((program.to_string(), args.to_vec()));
            Ok(self.output.clone())
        }
    }

    fn write_config(dir: &Path, storage: &Path, account: Option<&str>) -> PathBuf {
        let config_path = dir.join("ov.conf");
        let account_json = account
            .map(|account| format!(r#","default_account":"{account}""#))
            .unwrap_or_default();
        std::fs::write(
            &config_path,
            format!(
                r#"{{"storage":{{"workspace":"{}"}}{account_json}}}"#,
                storage.display()
            ),
        )
        .expect("ov.conf should be written");
        config_path
    }

    fn write_metadata(
        code_indexes: &Path,
        resource_uri: &str,
        account_id: &str,
        status: &str,
    ) -> (PathBuf, PathBuf, PathBuf) {
        let resource_root = code_indexes.join("acct-key").join("resource-key");
        let workspace = resource_root.join("active").join("workspace");
        let index = workspace.join(".codegraph");
        std::fs::create_dir_all(&index).expect("index evidence should be created");
        let metadata_path = resource_root.join("metadata.json");
        std::fs::write(
            &metadata_path,
            format!(
                r#"{{
                    "resource_uri":"{resource_uri}",
                    "account_id":"{account_id}",
                    "status":"{status}",
                    "source_fingerprint":"sha256:test",
                    "workspace_path":"{}",
                    "index_path":"{}"
                }}"#,
                workspace.display(),
                index.display()
            ),
        )
        .expect("metadata should be written");
        (metadata_path, workspace, index)
    }

    fn write_metadata_with_paths(
        resource_root: &Path,
        resource_uri: &str,
        account_id: &str,
        workspace: &Path,
        index: &Path,
    ) {
        std::fs::write(
            resource_root.join("metadata.json"),
            format!(
                r#"{{
                    "resource_uri":"{resource_uri}",
                    "account_id":"{account_id}",
                    "status":"ready",
                    "source_fingerprint":"sha256:test",
                    "workspace_path":"{}",
                    "index_path":"{}"
                }}"#,
                workspace.display(),
                index.display()
            ),
        )
        .expect("metadata should be written");
    }

    #[cfg(unix)]
    fn symlink_dir(target: &Path, link: &Path) {
        std::os::unix::fs::symlink(target, link).expect("directory symlink should be created");
    }

    #[cfg(windows)]
    fn symlink_dir(target: &Path, link: &Path) {
        std::os::windows::fs::symlink_dir(target, link)
            .expect("directory symlink should be created");
    }

    #[test]
    fn codegraph_resolves_ready_metadata_from_local_ov_config() {
        let dir = tempfile::tempdir().expect("tempdir");
        let storage = dir.path().join("storage");
        let code_indexes = storage.join("code_indexes");
        let config_path = write_config(dir.path(), &storage, Some("acct"));
        let (_metadata_path, workspace, index) =
            write_metadata(&code_indexes, RESOURCE_URI, "acct", "ready");

        let resolver =
            CodegraphResolver::from_config_path(&config_path, None).expect("config should load");
        let resolved = resolver
            .resolve_workspace(RESOURCE_URI)
            .expect("ready metadata should resolve");

        assert_eq!(resolved.account_id, "acct");
        assert_eq!(resolved.workspace_path, workspace.canonicalize().unwrap());
        assert_eq!(resolved.index_path, index.canonicalize().unwrap());
        assert_eq!(resolved.status, "ready");
    }

    #[test]
    fn codegraph_fails_closed_for_non_ready_and_malformed_metadata() {
        let dir = tempfile::tempdir().expect("tempdir");
        let storage = dir.path().join("storage");
        let code_indexes = storage.join("code_indexes");
        let config_path = write_config(dir.path(), &storage, Some("acct"));
        write_metadata(&code_indexes, RESOURCE_URI, "acct", "building");

        let resolver =
            CodegraphResolver::from_config_path(&config_path, None).expect("config should load");
        let error = resolver
            .resolve_workspace(RESOURCE_URI)
            .expect_err("non-ready metadata should fail");
        assert!(error.to_string().contains("not ready"));

        let malformed_root = storage.join("code_indexes").join("bad").join("resource");
        std::fs::create_dir_all(&malformed_root).unwrap();
        std::fs::write(
            malformed_root.join("metadata.json"),
            "{\"status\":\"ready\"",
        )
        .unwrap();
        let error = resolver
            .resolve_workspace("viking://resources/other")
            .expect_err("malformed metadata should fail closed");
        assert!(error.to_string().contains("malformed"));
    }

    #[test]
    fn codegraph_fails_closed_for_invalid_workspace_evidence() {
        let dir = tempfile::tempdir().expect("tempdir");
        let storage = dir.path().join("storage");
        let code_indexes = storage.join("code_indexes");
        let config_path = write_config(dir.path(), &storage, Some("acct"));
        let (_metadata_path, workspace, _index) =
            write_metadata(&code_indexes, RESOURCE_URI, "acct", "ready");
        std::fs::remove_dir_all(workspace.join(".codegraph")).unwrap();

        let resolver =
            CodegraphResolver::from_config_path(&config_path, None).expect("config should load");
        assert!(
            resolver.resolve_workspace(RESOURCE_URI).is_err(),
            "missing .codegraph evidence should fail"
        );

        let outside = dir.path().join("outside-checkout");
        let outside_index = outside.join(".codegraph");
        std::fs::create_dir_all(&outside_index).unwrap();
        let resource_root = code_indexes.join("acct-key").join("other-resource");
        std::fs::create_dir_all(&resource_root).unwrap();
        std::fs::write(
            resource_root.join("metadata.json"),
            format!(
                r#"{{
                    "resource_uri":"viking://resources/outside",
                    "account_id":"acct",
                    "status":"ready",
                    "source_fingerprint":"sha256:test",
                    "workspace_path":"{}",
                    "index_path":"{}"
                }}"#,
                outside.display(),
                outside_index.display()
            ),
        )
        .unwrap();

        assert!(
            resolver
                .resolve_workspace("viking://resources/outside")
                .is_err(),
            "workspace outside code_indexes active/workspace should fail"
        );
    }

    #[test]
    fn codegraph_fails_closed_for_workspace_symlink_escape() {
        let dir = tempfile::tempdir().expect("tempdir");
        let storage = dir.path().join("storage");
        let code_indexes = storage.join("code_indexes");
        let config_path = write_config(dir.path(), &storage, Some("acct"));
        let resource_root = code_indexes.join("acct-key").join("symlink-workspace");
        let active = resource_root.join("active");
        std::fs::create_dir_all(&active).unwrap();
        let outside_workspace = dir.path().join("outside-workspace");
        let outside_index = outside_workspace.join(".codegraph");
        std::fs::create_dir_all(&outside_index).unwrap();
        let workspace_link = active.join("workspace");
        symlink_dir(&outside_workspace, &workspace_link);
        write_metadata_with_paths(
            &resource_root,
            "viking://resources/symlink-workspace",
            "acct",
            &workspace_link,
            &workspace_link.join(".codegraph"),
        );

        let resolver =
            CodegraphResolver::from_config_path(&config_path, None).expect("config should load");
        assert!(
            resolver
                .resolve_workspace("viking://resources/symlink-workspace")
                .is_err(),
            "active/workspace symlink escaping code_indexes should fail"
        );
    }

    #[test]
    fn codegraph_fails_closed_for_codegraph_symlink_escape() {
        let dir = tempfile::tempdir().expect("tempdir");
        let storage = dir.path().join("storage");
        let code_indexes = storage.join("code_indexes");
        let config_path = write_config(dir.path(), &storage, Some("acct"));
        let (_metadata_path, workspace, _index) = write_metadata(
            &code_indexes,
            "viking://resources/symlink-index",
            "acct",
            "ready",
        );
        std::fs::remove_dir_all(workspace.join(".codegraph")).unwrap();
        let outside_index = dir.path().join("outside-index");
        std::fs::create_dir_all(&outside_index).unwrap();
        symlink_dir(&outside_index, &workspace.join(".codegraph"));

        let resolver =
            CodegraphResolver::from_config_path(&config_path, None).expect("config should load");
        assert!(
            resolver
                .resolve_workspace("viking://resources/symlink-index")
                .is_err(),
            ".codegraph symlink escaping managed workspace should fail"
        );
    }

    #[test]
    fn codegraph_ignores_mismatched_resource_and_account() {
        let dir = tempfile::tempdir().expect("tempdir");
        let storage = dir.path().join("storage");
        let code_indexes = storage.join("code_indexes");
        let config_path = write_config(dir.path(), &storage, Some("acct"));
        write_metadata(&code_indexes, "viking://resources/other", "acct", "ready");
        write_metadata(&code_indexes, RESOURCE_URI, "other-account", "ready");

        let resolver =
            CodegraphResolver::from_config_path(&config_path, None).expect("config should load");
        assert!(
            resolver.resolve_workspace(RESOURCE_URI).is_err(),
            "mismatched resource/account metadata should not resolve"
        );
    }

    #[test]
    fn codegraph_native_args_allow_readonly_commands_and_inject_workspace() {
        let workspace = PathBuf::from("/ov/code_indexes/acct/res/active/workspace");

        assert_eq!(
            build_codegraph_native_args(&["status".to_string()], &workspace).unwrap(),
            vec![
                "status".to_string(),
                workspace.to_string_lossy().to_string()
            ]
        );
        assert_eq!(
            build_codegraph_native_args(
                &[
                    "callers".to_string(),
                    "BuildRoadHazardGroundProjectionContext".to_string(),
                    "-l".to_string(),
                    "20".to_string()
                ],
                &workspace
            )
            .unwrap(),
            vec![
                "callers".to_string(),
                "BuildRoadHazardGroundProjectionContext".to_string(),
                "-l".to_string(),
                "20".to_string(),
                "-p".to_string(),
                workspace.to_string_lossy().to_string()
            ]
        );

        for args in [
            vec!["init".to_string()],
            vec!["affected".to_string()],
            vec!["unknown".to_string()],
            vec!["query".to_string(), "--path=/tmp/checkout".to_string()],
            vec!["query".to_string(), "-p/tmp/checkout".to_string()],
            vec!["query".to_string(), "-p=/tmp/checkout".to_string()],
            vec!["query".to_string(), "-pfoo".to_string()],
            vec![
                "files".to_string(),
                "--path".to_string(),
                "/tmp/checkout".to_string(),
            ],
            vec![
                "node".to_string(),
                "-p".to_string(),
                "/tmp/checkout".to_string(),
            ],
        ] {
            assert!(
                validate_readonly_native_args(&args).is_err(),
                "{args:?} should be rejected before spawn"
            );
        }
    }

    #[test]
    fn codegraph_attached_short_path_override_never_reaches_runner() {
        let workspace = PathBuf::from("/ov/code_indexes/acct/res/active/workspace");
        let mut runner = FakeRunner {
            calls: RefCell::new(Vec::new()),
            output: NativeProcessOutput {
                exit_code: 0,
                stdout: b"should not run\n".to_vec(),
                stderr: Vec::new(),
            },
        };
        let mut stdout = Vec::new();
        let mut stderr = Vec::new();

        let error = execute_native_with_runner(
            &mut runner,
            &["query".to_string(), "-p/tmp/checkout".to_string()],
            &workspace,
            &mut stdout,
            &mut stderr,
        )
        .expect_err("attached -p path override should fail before spawn");

        assert!(
            error.to_string().contains("-p/--path"),
            "error should identify forbidden path override"
        );
        assert!(
            runner.calls.borrow().is_empty(),
            "forbidden path override must not reach runner"
        );
        assert!(stdout.is_empty());
        assert!(stderr.is_empty());
    }

    #[test]
    fn codegraph_fake_runner_receives_injected_workspace_and_preserves_output() {
        let workspace = PathBuf::from("/ov/code_indexes/acct/res/active/workspace");
        let mut runner = FakeRunner {
            calls: RefCell::new(Vec::new()),
            output: NativeProcessOutput {
                exit_code: 7,
                stdout: b"native stdout\n".to_vec(),
                stderr: b"native stderr\n".to_vec(),
            },
        };
        let mut stdout = Vec::new();
        let mut stderr = Vec::new();

        let exit_code = execute_native_with_runner(
            &mut runner,
            &["query".to_string(), "RoadHazard".to_string()],
            &workspace,
            &mut stdout,
            &mut stderr,
        )
        .expect("fake runner should execute");

        assert_eq!(exit_code, 7);
        assert_eq!(stdout, b"native stdout\n");
        assert_eq!(stderr, b"native stderr\n");
        let calls = runner.calls.borrow();
        assert_eq!(calls.len(), 1);
        assert_eq!(calls[0].0, "codegraph");
        assert_eq!(
            calls[0].1,
            vec![
                "query".to_string(),
                "RoadHazard".to_string(),
                "-p".to_string(),
                workspace.to_string_lossy().to_string()
            ]
        );
    }
}
