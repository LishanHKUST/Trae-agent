"""Coordinator implementing a transactional Saga workflow for Trae Agent."""

from __future__ import annotations

import contextlib
import inspect
import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Iterable
from uuid import uuid4

from saga_planner.exceptions import SagaCompensationError, SagaExecutionError
from saga_planner.models import SagaExecution, SagaStatus, SagaStep

LoggerLike = logging.Logger
AsyncCallable = Callable[..., Awaitable[Any] | Any]


class SagaPlanner:
    """Orchestrates transactional workflows around agent executions."""

    def __init__(
        self,
        git_client: Any,
        neon_client: Any,
        filesystem_client: Any,
        testing_client: Any,
        *,
        base_branch: str = "master",
        logger: LoggerLike | None = None,
    ) -> None:
        for name, client in {
            "git_client": git_client,
            "neon_client": neon_client,
            "filesystem_client": filesystem_client,
            "testing_client": testing_client,
        }.items():
            if client is None:
                raise ValueError(f"{name} is required for SagaPlanner")

        self.git_client = git_client
        self.neon_client = neon_client
        self.filesystem_client = filesystem_client
        self.testing_client = testing_client
        self.base_branch = base_branch
        self.logger = logger or logging.getLogger(__name__)

    async def execute_agent_request(
        self, request: str, agent_executor: Callable[[str], Awaitable[Any]]
    ) -> SagaExecution:
        """Execute a request within a Saga transaction."""

        saga_id = str(uuid4())
        git_branch = self._format_branch_name(prefix="tx", unique_id=saga_id.split("-")[0])
        neon_branch = f"{git_branch}-db"
        saga = SagaExecution(saga_id=saga_id, request=request)
        saga.context.update(
            {
                "git_branch": git_branch,
                "neon_branch": neon_branch,
            }
        )

        git_step = SagaStep(
            name="create_git_branch",
            forward_action=lambda: self.git_client.create_branch(git_branch, self.base_branch),
            compensating_action=lambda: self.git_client.delete_branch(git_branch, force=True),
        )
        neon_step = SagaStep(
            name="create_neon_branch",
            forward_action=lambda: self.neon_client.create_branch(neon_branch),
            compensating_action=lambda: self.neon_client.delete_branch(neon_branch),
        )
        saga.steps = [git_step, neon_step]

        executed_steps: list[SagaStep] = []
        self.logger.info("Starting saga %s for request: %s", saga_id, request)

        try:
            saga.status = SagaStatus.EXECUTING_FORWARD
            for step in saga.steps:
                self.logger.info("Executing saga step: %s", step.name)
                step.status = SagaStatus.EXECUTING_FORWARD
                step.result = await self._invoke(step.forward_action)
                step.status = SagaStatus.COMPLETED
                executed_steps.append(step)

            self.logger.info("Running agent executor on branch %s", git_branch)
            saga.context["agent_result"] = await self._invoke(agent_executor, git_branch)

            commit_message = f"Saga {saga_id} transaction commit"
            self.logger.info("Committing changes on branch %s", git_branch)
            commit_hash = await self._invoke(
                self.git_client.commit_all_changes, git_branch, commit_message
            )
            saga.context["git_commit"] = commit_hash

            saga.status = SagaStatus.TESTING
            self.logger.info("Executing test suite for saga %s", saga_id)
            test_result = await self._invoke(
                self.testing_client.run_tests, git_branch, neon_branch
            )
            saga.context["test_result"] = test_result
            if not self._tests_passed(test_result):
                raise SagaExecutionError("Automated tests failed for the staged changes")

            saga.status = SagaStatus.COMMITTING
            self.logger.info("Merging branch %s into %s", git_branch, self.base_branch)
            await self._invoke(self.git_client.merge_branch, git_branch, self.base_branch)
            self.logger.info("Promoting Neon branch %s", neon_branch)
            await self._invoke(self.neon_client.promote_branch, neon_branch, self.base_branch)

            self.logger.info("Cleaning up temporary branches")
            await self._invoke(self.git_client.delete_branch, git_branch, False)
            await self._invoke(self.neon_client.delete_branch, neon_branch)
            await self._invoke(self.filesystem_client.cleanup)

            saga.status = SagaStatus.COMPLETED
            self.logger.info("Saga %s completed successfully", saga_id)
            return saga

        except Exception as exc:  # noqa: BLE001
            saga.error = str(exc)
            self.logger.exception("Saga %s failed: %s", saga_id, exc)
            saga.status = SagaStatus.ROLLING_BACK
            try:
                await self._rollback(executed_steps)
            except SagaCompensationError:
                saga.status = SagaStatus.FAILED
                raise
            finally:
                with contextlib.suppress(Exception):
                    await self._invoke(self.filesystem_client.cleanup)
            saga.status = SagaStatus.FAILED
            if isinstance(exc, SagaExecutionError):
                raise
            raise SagaExecutionError(str(exc)) from exc

    async def _rollback(self, executed_steps: Iterable[SagaStep]) -> None:
        """Run compensating actions in reverse order."""

        for step in reversed(list(executed_steps)):
            if not step.compensating_action:
                continue
            try:
                self.logger.warning("Rolling back saga step: %s", step.name)
                step.status = SagaStatus.ROLLING_BACK
                await self._invoke(step.compensating_action)
                step.status = SagaStatus.COMPLETED
            except Exception as exc:  # noqa: BLE001
                step.status = SagaStatus.FAILED
                self.logger.critical(
                    "Compensation for step %s failed: %s", step.name, exc
                )
                raise SagaCompensationError(
                    f"Compensation for step {step.name} failed"
                ) from exc

    async def _invoke(self, func: AsyncCallable, *args: Any, **kwargs: Any) -> Any:
        result = func(*args, **kwargs)
        if inspect.isawaitable(result):
            return await result
        return result

    def _format_branch_name(self, *, prefix: str, unique_id: str | None = None) -> str:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        suffix = unique_id or uuid4().hex[:8]
        return f"{prefix}-{timestamp}-{suffix}"

    @staticmethod
    def _tests_passed(test_result: Any) -> bool:
        if isinstance(test_result, dict):
            if "success" in test_result:
                return bool(test_result["success"])
            if "passed" in test_result:
                return bool(test_result["passed"])
        success_attr = getattr(test_result, "success", None)
        if success_attr is not None:
            return bool(success_attr)
        exit_code = getattr(test_result, "exit_code", None)
        if exit_code is not None:
            return exit_code == 0
        return bool(test_result)
