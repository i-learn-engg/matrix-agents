"""ledger_observer: Separate OS process for TDD audit trail writes.

Run as: python -m matrix_core.ledger_observer

Security boundary:
  - Uses matrix_ledger DB role (INSERT-only on tdd_ledger)
  - Uses matrix_app DB role for crash-recovery UPDATE on pipeline_runs
  - Read-only filesystem (Docker: read_only: true)
  - Must NOT be imported by matrix_core.agents (import-linter contract, Story 1.2)
"""
