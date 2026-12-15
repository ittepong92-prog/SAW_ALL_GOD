# Local device diagnostics — P0 increment

Run from an authorized local session using the project's installed package or PYTHONPATH=src:

- python -m saw_all_god.device_diagnostics
- python -m saw_all_god.device_diagnostics --screen

The first command returns OS and Python version. The second opts in to Windows screen logical resolution, monitor count and read-only input desktop accessibility. Unsupported or unavailable states are reported explicitly. No screenshot pixels, device IDs, user names, paths, tokens or application contents are collected. No network listener, privilege escalation, persistence, device switching or input injection is provided.

This is a local diagnostic building block, not a remote authentication service. A future host adapter must bind grants to authenticated owners, devices and actions, enforce current revocation, and require appropriate user consent before collecting screen pixels or sending input. Desktop metadata does not establish GUI control or streaming capability.

Tests: PYTHONPATH=src python -m unittest discover -s tests -v
