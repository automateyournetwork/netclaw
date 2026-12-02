# R16 client design

## HUD

A protected Border advertises the SSO capability and lists its configured providers. The user chooses a provider by its display label. The HUD opens the Border's HTTPS authorization URL in the top-level browser. The callback establishes the existing installation-scoped owner cookie and returns to the HUD. Session inspection supplies the local subject and memory-only CSRF token used by private workspaces. Named local sign-in remains available under the Border's enforcement policy.

## VS Code and CLI

Both clients bind to the selected Border and installation before requesting a device grant. For a named HA group they also verify the signed cluster identity. The client displays the verification URL and user code. The user enters the code at that Border in a separate browser. Polling respects the server interval, increases it after a slowdown, and ends on cancellation, denial or expiry. The device code and an additional S256 verifier stay in process memory. An authorized exchange returns a standard Border session. VS Code uses its existing SecretStorage. The CLI keeps only the Border cookie and profile binding in its private user directory. [IETF device authorization grant](https://www.rfc-editor.org/rfc/rfc8628.html)

## Mobile

The verified Mobile profile opens the Border's HTTPS authorization URL in the system browser. The app creates a fresh cryptographic state and S256 verifier for each attempt. It accepts only the registered reverse-domain callback `ca.automateyournetwork.netclaw.mobile:/sso/complete` with a matching state and one short-lived code. Redemption goes to the original Border, with the original installation and group binding. Closing the sign-in screen abandons the attempt. A cold-start callback has no verifier and cannot create a session. Mobile uses the existing secure session store and clears the previous user's private views on account changes. [IETF native application authorization](https://www.rfc-editor.org/rfc/rfc8252.html)

## Qualification

Exercise success, cancellation, delayed completion, expiry, malformed destinations, account changes and loss of group authority. Verify that each client retains existing local login and revocation behavior. Verify provider registration and production identity-policy claims separately from local client qualification.

## Using the clients

In the HUD, choose **Sign in with** and the provider name. Once signed in, **Renew with** reauthenticates the same account. **Sign out** ends the Border session. When the provider supports a browser logout, the HUD offers a separate link to end the upstream session.

In VS Code, select the protected Border connection and run the existing **Sign in to cloud Border** command. Choose the provider and either open the verification page or use a browser on another device. Run the same command while signed in to renew. On Mobile, verify the Border profile, choose **Sign in with SSO**, and complete the system-browser prompt. **Renew SSO session** starts a fresh provider exchange and preserves the session’s absolute deadline.

On a POSIX host, run `netclaw sso providers --origin ORIGIN --installation UUID`, then `netclaw sso login --origin ORIGIN --installation UUID --provider ID`. The CLI prints a verification address and short user code. For a named HA group, supply the trusted anchor fingerprint with `--anchor` on first login. The `status`, `renew` and `logout` commands use the same origin and installation arguments. Each saved session belongs to one OS user. Concurrent updates compare the previous cookie under a file lock before changing local state.

Named administrators can select a Border account in any graphical client and explicitly link or unlink an external issuer and subject. The CLI exposes the same actions with `--name`, `--issuer` and `--subject`. These changes use the existing authenticated administrator and CSRF checks.
