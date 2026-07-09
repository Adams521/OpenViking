from vikingbot.channels.access_policy import (
    RESOURCE_QA_ACCESS_MODE,
    RESOURCE_QA_ALLOWED_TOOLS,
    RESOURCE_QA_DISABLED_TOOLS,
    apply_channel_access_policy,
)


def test_disabled_tools_do_not_imply_readonly_access():
    metadata = apply_channel_access_policy(disabled_tools=["web_search"])

    assert metadata["disabled_tools"] == ["web_search"]
    assert "access_mode" not in metadata


def test_readonly_access_applies_complete_tool_policy():
    metadata = apply_channel_access_policy(
        {"disabled_tools": ["message", "web_search"]},
        disabled_tools=["exec"],
        access_mode=RESOURCE_QA_ACCESS_MODE,
    )

    assert metadata["access_mode"] == RESOURCE_QA_ACCESS_MODE
    assert metadata["allowed_tools"] == RESOURCE_QA_ALLOWED_TOOLS
    for tool_name in (
        "openviking_code_status",
        "openviking_code_symbols",
        "openviking_code_definition",
        "openviking_code_callers",
        "openviking_code_callees",
        "openviking_code_impact",
    ):
        assert tool_name in metadata["allowed_tools"]
    assert metadata["disabled_tools"].count("web_search") == 1
    for tool_name in RESOURCE_QA_DISABLED_TOOLS:
        assert tool_name in metadata["disabled_tools"]
    assert "openviking_add_resource" not in metadata["allowed_tools"]
    assert "exec" not in metadata["allowed_tools"]
    assert "read_file" not in metadata["allowed_tools"]
