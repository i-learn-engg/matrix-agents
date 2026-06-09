"""StackToolingAdapter Protocol — the only interface stack adapters may implement.

S5 (architecture): StackToolingAdapter must include declared_tooling_workspace()
so the C3 blast-radius enforcement can whitelist legitimate build-system side effects
(caches, generated sources, lockfile updates) without blocking legitimate writes.

Contract 3 (import-linter): stack adapters in stacks/ may only import from
matrix_core.capability — never from agents, state, graph, or db.
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class StackToolingAdapter(Protocol):
    """Uniform interface for all certified Phase 1 tech stacks.

    Implemented by each stack in stacks/<stack-name>/adapter.py.
    The kernel never has stack-specific command strings (NFR-8).
    """

    def detect_test_command(self, project_root: str) -> list[str]:
        """Return the command to run the stack's test suite as argv list."""
        ...

    def run_tests(self, project_root: str) -> tuple[int, str]:
        """Run tests; return (exit_code, combined stdout+stderr output)."""
        ...

    def run_lint(self, project_root: str) -> tuple[int, str]:
        """Run linting; return (exit_code, combined output).

        Must include @AC annotation-presence check per A4 (architecture).
        """
        ...

    def build(self, project_root: str) -> tuple[int, str]:
        """Build the project artefact; return (exit_code, combined output)."""
        ...

    def scaffold(self, project_root: str, template: str) -> None:
        """Scaffold a new project from the named template."""
        ...

    def declared_tooling_workspace(self, project_root: str) -> list[str]:
        """Return path patterns the adapter is permitted to write under project_root.

        C3 (blast-radius enforcement) whitelists these paths so that
        build-system side effects (caches, lockfile updates) are not
        treated as out-of-radius writes. Paths are relative to project_root.
        Example: ["target/", ".gradle/", "build/", "node_modules/"]
        """
        ...
