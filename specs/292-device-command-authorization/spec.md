# 292 – Multivendor device command authorization

The multivendor CLI must distinguish native display filters from commands sent to a host shell. Only bounded, literal read forms may reach shell-backed devices. A single raw read and a fleet read must use the same policy, even when separate change tools are enabled. Reject ambiguous input before device credentials or SSH. Preserve ordinary native show commands, supported display filters and FRR route reads. No live device access is required.
