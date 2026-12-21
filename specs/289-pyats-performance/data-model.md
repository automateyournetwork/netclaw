# Collection state

**Inventory generation.** An immutable file identity and dependency snapshot. A native or selective candidate becomes current only after validation. A bad candidate raises an error and leaves the last good generation in memory. Dynamic selection invalidates static reuse.

**Scope.** A server or trusted launcher owns the access lifetime and any shared budget. Client parameters do not establish scope. A different principal, inventory, command context or expired scope cannot inherit a connection.

**Reservation.** Preflight admits an entire batch of names and minimum CLI work atomically. Each dispatch spends one reservation. Extra commands require capacity before execution. Unused CLI capacity returns after definitive worker exit. An unconfirmed dispatch never returns capacity for automatic replay.

**Worker lease.** Pending, executing, cancelling or quarantined, then finished. A blocked worker retains its slot and device until its finalizer runs. A reusable connection becomes idle only on confirmed success. Release, error, expiry or shutdown retire the connection.

**Answer.** The original tool result with optional budget metadata. Legacy, compact text or structured wire encoding must preserve logical fields and errors.
