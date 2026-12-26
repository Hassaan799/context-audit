"""Run the paired benchmark from a checkout without installing it."""

from context_audit_local.benchmark import benchmark, main

__all__ = ["benchmark", "main"]


if __name__ == "__main__":
    main()
