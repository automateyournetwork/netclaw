# Diagnosis and options

On the Linux VM, the HUD uses a user-installed Node 24.24.0 executable and the distribution's npm. The system Node 22.22.1 uses module ABI 127. The HUD executable requires 137. An ordinary offline install chooses the distribution's node-gyp defaults. Both optional addons loaded by ssh2 depend on libnode.so.127. Loading either one directly produces an ABI error and a shutdown signal. A plain process exits normally. The ssh2 import can appear to succeed because the library handles failed optional imports.

A separate failure occurs in the HUD test harness. After a signal the child has a signalCode and a null exitCode. Waiting for another exit event in teardown prevents a useful failure report.

Prefer a matching build toolchain with a verified exit probe. Changing the SSH implementation, pinning an older runtime, omitting optional dependencies or suppressing install scripts would invalidate the test. Merely accepting an early server exit could hide an authentication regression.
