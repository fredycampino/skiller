import pytest

from skiller.domain.tool.tool_contract import ToolPolicyResult, ToolPolicyStatus, ToolRequest

pytestmark = pytest.mark.unit


def test_wait_approval_preserves_request_without_authorizing_execution() -> None:
    request = ToolRequest()
    result = ToolPolicyResult.wait_approval(request)

    assert result.status == ToolPolicyStatus.WAIT_APPROVAL
    assert result.request is request
    assert result.error is None
