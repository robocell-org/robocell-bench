"""Run the installed Recovery-v0 client."""

from robocell_bench_checks.client import (
    Environment,
    Observation,
    Recovery,
    Transition,
    main,
)

__all__ = ["Environment", "Observation", "Recovery", "Transition", "main"]

if __name__ == "__main__":
    main()
