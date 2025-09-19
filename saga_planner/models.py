"""Data models supporting the Saga planner orchestration."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, Dict, List, Optional, Protocol


class SupportsAwaitable(Protocol):
    """Protocol describing callables returning awaitables."""

    def __call__(self, *args: Any, **kwargs: Any) -> Awaitable[Any] | Any:
        ...


class SagaStatus(Enum):
    """Lifecycle states for Saga executions and individual steps."""

    PENDING = "pending"
    EXECUTING_FORWARD = "executing_forward"
    TESTING = "testing"
    COMMITTING = "committing"
    COMPLETED = "completed"
    ROLLING_BACK = "rolling_back"
    FAILED = "failed"


@dataclass
class SagaStep:
    """A single forward step paired with a compensating action."""

    name: str
    forward_action: SupportsAwaitable
    compensating_action: SupportsAwaitable
    status: SagaStatus = SagaStatus.PENDING
    result: Any | None = None


@dataclass
class SagaExecution:
    """Aggregate record capturing Saga orchestration metadata."""

    saga_id: str
    request: str
    status: SagaStatus = SagaStatus.PENDING
    steps: List[SagaStep] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
