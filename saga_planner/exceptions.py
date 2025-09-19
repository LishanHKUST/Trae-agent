"""Custom exception hierarchy for Saga orchestration."""


class SagaExecutionError(RuntimeError):
    """Raised when a forward Saga step or validation stage fails."""


class SagaCompensationError(RuntimeError):
    """Raised when a compensating action fails during rollback."""
