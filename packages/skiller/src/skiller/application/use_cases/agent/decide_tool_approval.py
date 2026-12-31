from dataclasses import dataclass
from enum import Enum

from skiller.domain.run.run_model import RunStatus
from skiller.domain.run.run_store_port import RunStorePort
from skiller.domain.run.steering_model import SteeringToolApprovalDecision, ToolApprovalDecision
from skiller.domain.shared.steering_port import SteeringPort


class DecideToolApprovalStatus(str, Enum):
    ENQUEUED = "ENQUEUED"
    INVALID_RUN_ID = "INVALID_RUN_ID"
    INVALID_APPROVAL_ID = "INVALID_APPROVAL_ID"
    RUN_NOT_FOUND = "RUN_NOT_FOUND"
    NOT_RUNNING = "NOT_RUNNING"


@dataclass(frozen=True)
class DecideToolApprovalInput:
    run_id: str
    approval_id: str
    decision: ToolApprovalDecision


@dataclass(frozen=True)
class DecideToolApprovalResult:
    status: DecideToolApprovalStatus
    run_id: str
    item: SteeringToolApprovalDecision | None = None
    error: str | None = None


class DecideToolApprovalUseCase:
    def __init__(self, store: RunStorePort, steering: SteeringPort) -> None:
        self.store = store
        self.steering = steering

    def execute(self, request: DecideToolApprovalInput) -> DecideToolApprovalResult:
        run_id = request.run_id
        if not run_id.strip():
            return DecideToolApprovalResult(
                DecideToolApprovalStatus.INVALID_RUN_ID, run_id, error="run_id is required"
            )
        if not request.approval_id.strip():
            return DecideToolApprovalResult(
                DecideToolApprovalStatus.INVALID_APPROVAL_ID,
                run_id,
                error="approval_id is required",
            )
        run = self.store.get_run(run_id)
        if run is None:
            return DecideToolApprovalResult(
                DecideToolApprovalStatus.RUN_NOT_FOUND, run_id, error=f"Run '{run_id}' not found"
            )
        if run.status != RunStatus.RUNNING.value:
            return DecideToolApprovalResult(
                DecideToolApprovalStatus.NOT_RUNNING, run_id, error=f"Run '{run_id}' is not running"
            )
        item = SteeringToolApprovalDecision(request.approval_id, request.decision)
        self.steering.append(run_id, item)
        return DecideToolApprovalResult(DecideToolApprovalStatus.ENQUEUED, run_id, item=item)
