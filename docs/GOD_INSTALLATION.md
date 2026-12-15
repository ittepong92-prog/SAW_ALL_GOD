# Owner-approved installation and account access

Status: local installer prototype and architecture proposal. No fleet deployment, remote control, OAuth integration, mobile native app, or automatic enrollment is implemented.

## Local installation (Windows, macOS, Linux)

Prerequisite: Python 3.11+, a reviewed SAW_ALL_GOD wheel built from an approved version, and its expected SHA-256 obtained independently from a trusted publisher or build record. No release wheel is published by this change. A matching digest alone does not establish publisher authenticity.

From a trusted checkout, inspect the plan:

```sh
python scripts/local_install.py /path/to/saw_all_god-0.1.0-py3-none-any.whl --sha256 EXPECTED_SHA256
```

After reviewing the package and plan, the owner may repeat the command with `--install`. It creates a fresh local .god-venv, installs the selected wheel without package index access or dependencies, and does not start the application. Do not use elevated privileges. On failure, stop and inspect the new environment; do not overwrite an existing one. Run the app manually following README.md. Uninstall by stopping the app and removing only its isolated environment after confirming the path. Preserve user data according to the owner's instructions.

## Platform coverage

- Desktop Windows/macOS/Linux: local Python package, owner-run installer; platform-specific end-to-end verification pending.
- iOS/iPadOS/Android: browser interface to an authorized private runtime, not an OS-wide agent; mobile access testing pending.
- GitHub Codespaces/cloud: existing private development setup, subject to owner approval and costs. No provisioning by the installer.
- Other devices: use only explicitly supported vendor APIs and approved device enrollment. Unsupported devices remain unsupported.

Devices are clients of the existing platform architecture, not additional provider slots. Keep the ten-platform limit.

## Sign-in design (not implemented)

Use official provider sign-in pages or authorized APIs. For native OAuth clients, use the external user agent and PKCE where supported, verify the issuer and redirect, and request least privilege. For supported GitHub device authorization, use the provider's documented flow, display the legitimate verification URI, and let the account owner authenticate and consent. Do not capture passwords, MFA codes, browser cookies, session tokens, or authorization from unrelated accounts. Respect denied consent, MFA and revocation. Do not automatically click approval or account creation controls.

A future device registry requires explicit per-device enrollment, verified identity, capability scope, owner-visible activity, and revocation. It must not scan for or install to other devices, silently persist, auto-start, elevate privileges, remotely execute arbitrary commands, or recover access after revocation. Separate authentication from device-action authorization. Device-management APIs may be used only for an owner's specifically enrolled devices and individually authorized operations. No blanket device control.

## Validation

Four new unit tests passed in an isolated Python test workspace: dry-run, digest mismatch, existing environment, and approved local pip command. Installation subprocess and environment creation were mocked in the positive test. No real wheel installation, OS-specific validation, full repository regression, or OAuth session was run. Future testing must verify a signed/reviewed wheel, install/uninstall on each supported OS, revocation, and account isolation.

## References
- Python Packaging User Guide: https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/
- RFC 8252: https://www.rfc-editor.org/info/rfc8252/
- GitHub authorization: https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps
- Apple account-driven enrollment: https://developer.apple.com/documentation/devicemanagement/onboarding-users-with-account-driven-enrollment
