"""
OSPFv2 neighbour speaker (stdlib-only protocol engine).

RFC 2328 - OSPF Version 2.  (RFC 5340 / OSPFv3 lives in the sibling ``ospfv3``
package and is not used here.)

Scope: a standards-faithful *neighbour*.  It forms adjacencies (Hello, Database
Description, Link State Request/Update/Acknowledgment), reaches Full, holds an
LSDB and computes (but never installs) routes.  It originates only its own
Router-LSA, whose links describe its attached interfaces plus optional
loopback stubs.  It never redistributes, summarises or injects anything else.
"""

__version__ = "0.1.0"
