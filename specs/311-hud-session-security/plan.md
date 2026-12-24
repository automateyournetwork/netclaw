# Plan

Use the standard Node HMAC implementation to bind cookie records to the
installation, key and authentication mode. Reissue untrusted cookies after
fresh authentication. Use private, exclusive per-nonce receipts for the short
sign-in window. Align local route matching with the protected server and
test using only disposable homes and loopback HTTP and WebSocket clients.
