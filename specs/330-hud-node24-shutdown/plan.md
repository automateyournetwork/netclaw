# Plan

1. Capture the existing gateway and qualification state. Use a fresh Linux test directory and disposable home.
2. Keep the Node executable fixed. Compare the distribution build, a matching-header control and a matched toolchain. Check both native libraries and child termination, including the exact refusal path.
3. Add bounded regression coverage and correct the server fixture lifetime checks. Avoid runtime changes to authentication or device access.
4. Verify the entire HUD test discovery path with the same datastore fixture as CI. Run local terminal and Canvas regressions. Record tested setup, recovery and residual limits.
5. Check the original services, job definitions and PR heads again.
