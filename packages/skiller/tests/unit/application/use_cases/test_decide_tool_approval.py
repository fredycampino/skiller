from unittest.mock import Mock

import pytest

from skiller.application.use_cases.agent.decide_tool_approval import (
    DecideToolApprovalInput,
    DecideToolApprovalStatus,
    DecideToolApprovalUseCase,
)
from skiller.domain.run.run_store_port import RunStorePort
from skiller.domain.run.steering_model import ToolApprovalDecision
from skiller.domain.shared.steering_port import SteeringPort

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("run_id", "approval_id", "expected"),
    [
        (" ", "id", DecideToolApprovalStatus.INVALID_RUN_ID),
        ("run", " ", DecideToolApprovalStatus.INVALID_APPROVAL_ID),
        ("missing", "id", DecideToolApprovalStatus.RUN_NOT_FOUND),
        ("waiting", "id", DecideToolApprovalStatus.NOT_RUNNING),
    ],
)
def test_invalid_target_never_enqueues_decision(run_id, approval_id, expected) -> None:
    store = Mock(spec=RunStorePort)
    store.get_run.return_value = Mock(status="WAITING") if run_id == "waiting" else None
    steering = Mock(spec=SteeringPort)
    request = DecideToolApprovalInput(run_id, approval_id, ToolApprovalDecision.APPROVE)
    result = DecideToolApprovalUseCase(store, steering).execute(request)
    assert result.status == expected
    assert result.error and result.item is None
    steering.append.assert_not_called()
