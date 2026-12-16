# Local GUI diagnostic (draft)

Default: no input, no window. Opt-in: one left click confined to an explicitly
created, self-owned temporary test window. Run from the installed project or
with PYTHONPATH=src, only when the user is not interacting with the desktop:

- python -m saw_all_god.gui_selftest
- python -m saw_all_god.gui_selftest --confirm-local-click

Checks window ownership, visibility, foreground and cursor coordinates before
input. If the cursor moves before or after the test, reports interrupted
rather than overriding the user's new cursor position. Full pass requires
a verified target, a click-release event and successful cursor restoration.
The window is destroyed at exit. Input and focus checks are not atomic;
an input event cannot be conclusively attributed to this process, so this
is not an authorization boundary or proof of control over other programs.

Development evidence: an earlier local Windows prototype received a click
in its verified temporary window but intentionally skipped cursor restore
because the position changed. The final interruption-handling revision
has focused non-input tests; full opt-in Windows acceptance is pending
an idle desktop. No repeated physical click is made during this revision.
No arbitrary targets, networking, streaming, persistent service, secrets,
or device identifiers are included.
