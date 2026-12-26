"""Run Context Audit from a checkout without installing it."""

from context_audit_local.audit import audit, main, results

__all__ = ["audit", "main", "results"]


if __name__ == "__main__":
    main()
