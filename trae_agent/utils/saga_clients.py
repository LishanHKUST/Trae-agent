"""Local service client implementations used by the Saga planner."""

from __future__ import annotations

import asyncio
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from saga_planner.exceptions import SagaExecutionError

LOGGER = logging.getLogger(__name__)


class GitServiceClient:
    """Interact with a local git repository for Saga orchestration."""

    def __init__(self, repo_path: str, base_branch: str = "master") -> None:
        self.repo_path = Path(repo_path)
        self.base_branch = base_branch
        self.logger = logging.getLogger(f"{__name__}.git")

    async def create_branch(self, branch: str, base_branch: str | None = None) -> None:
        base = base_branch or self.base_branch
        await self._run(["git", "rev-parse", "--verify", base])
        await self._run(["git", "checkout", base])
        await self._run(["git", "checkout", "-B", branch, base])

    async def delete_branch(self, branch: str, force: bool = True) -> None:
        current_branch = await self._run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True
        )
        if current_branch == branch:
            await self._run(["git", "checkout", self.base_branch])
        args = ["git", "branch", "-D" if force else "-d", branch]
        await self._run(args)

    async def commit_all_changes(self, branch: str, message: str) -> str | None:
        await self._run(["git", "checkout", branch])
        status = await self._run(["git", "status", "--porcelain"], capture_output=True)
        if not status.strip():
            self.logger.info("No staged changes detected on branch %s", branch)
            return None
        await self._run(["git", "add", "-A"])
        await self._run(["git", "commit", "-m", message])
        commit_hash = await self._run(["git", "rev-parse", "HEAD"], capture_output=True)
        return commit_hash.strip()

    async def merge_branch(self, source_branch: str, target_branch: str | None = None) -> None:
        target = target_branch or self.base_branch
        await self._run(["git", "checkout", target])
        await self._run(["git", "merge", "--no-ff", source_branch])

    async def _run(
        self,
        command: Sequence[str],
        *,
        capture_output: bool = False,
    ) -> str:
        self.logger.debug("Running git command: %s", " ".join(command))
        try:
            process = await asyncio.to_thread(
                subprocess.run,
                command,
                cwd=self.repo_path,
                text=True,
                capture_output=True,
            )
        except FileNotFoundError as exc:
            raise SagaExecutionError("Git executable not found") from exc
        if process.returncode != 0:
            raise SagaExecutionError(
                f"Git command failed ({' '.join(command)}): {process.stderr.strip()}"
            )
        if capture_output:
            return (process.stdout or "").strip()
        return ""


class NeonServiceClient:
    """In-memory stub for managing Neon database branches."""

    def __init__(self) -> None:
        self.logger = logging.getLogger(f"{__name__}.neon")
        self._branches: set[str] = set()
        self._active_branch: str | None = None

    async def create_branch(self, branch: str) -> None:
        self.logger.info("Creating Neon branch %s", branch)
        self._branches.add(branch)

    async def delete_branch(self, branch: str) -> None:
        if branch in self._branches:
            self.logger.info("Deleting Neon branch %s", branch)
            self._branches.discard(branch)
            if self._active_branch == branch:
                self._active_branch = None

    async def promote_branch(self, branch: str, target_branch: str | None = None) -> None:
        if branch not in self._branches:
            raise SagaExecutionError(f"Neon branch {branch} does not exist")
        self.logger.info(
            "Promoting Neon branch %s into %s", branch, target_branch or "primary",
        )

    async def activate_branch(self, branch: str) -> None:
        if branch not in self._branches:
            raise SagaExecutionError(f"Cannot activate missing Neon branch {branch}")
        self._active_branch = branch
        self.logger.info("Activating Neon branch %s for operations", branch)

    async def deactivate_branch(self) -> None:
        if self._active_branch:
            self.logger.info("Deactivating Neon branch %s", self._active_branch)
        self._active_branch = None


class FilesystemServiceClient:
    """Lightweight filesystem context manager for branch-specific state."""

    def __init__(self, repo_path: str) -> None:
        self.repo_path = Path(repo_path)
        self.logger = logging.getLogger(f"{__name__}.fs")
        self.active_branch: str | None = None

    async def checkout_branch(self, branch: str) -> None:
        self.active_branch = branch
        self.logger.info("Switching filesystem context to branch %s", branch)

    async def cleanup(self) -> None:
        self.logger.info("Cleaning filesystem context for branch %s", self.active_branch)
        self.active_branch = None


@dataclass(slots=True)
class TestingServiceResult:
    success: bool
    exit_code: int
    stdout: str
    stderr: str


class TestingServiceClient:
    """Execute repository test suites and expose structured results."""

    def __init__(self, command: Sequence[str] | None = None, *, working_dir: str | None = None) -> None:
        self.command: Sequence[str] = command or ("uv", "run", "pytest")
        self.working_dir = Path(working_dir) if working_dir else None
        self.logger = logging.getLogger(f"{__name__}.testing")

    async def run_tests(self, git_branch: str, neon_branch: str | None = None) -> TestingServiceResult:
        cmd_display = " ".join(self.command)
        self.logger.info(
            "Running tests for git branch %s (neon branch %s) with command: %s",
            git_branch,
            neon_branch or "n/a",
            cmd_display,
        )
        try:
            process = await asyncio.create_subprocess_exec(
                *self.command,
                cwd=str(self.working_dir) if self.working_dir else None,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise SagaExecutionError(
                f"Test command not found: {self.command[0]}"
            ) from exc
        stdout, stderr = await process.communicate()
        stdout_text = stdout.decode().strip()
        stderr_text = stderr.decode().strip()
        success = process.returncode == 0
        if not success:
            self.logger.error(
                "Test command failed with code %s. Stdout: %s Stderr: %s",
                process.returncode,
                stdout_text,
                stderr_text,
            )
        else:
            self.logger.info("Test command succeeded")
        return TestingServiceResult(
            success=success,
            exit_code=process.returncode,
            stdout=stdout_text,
            stderr=stderr_text,
        )
