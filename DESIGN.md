# juped design notes

These design notes explain why juped keeps its json lines report sorted, small and free of runtime dependencies.

Goals: json lines for log files, nothing else.

- Deterministic output: findings are sorted before printing.
- No network access and no dependencies.
- Log rotation can split one event across two files, so the parser treats that case explicitly.
