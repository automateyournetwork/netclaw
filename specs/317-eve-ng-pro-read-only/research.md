# Research: EVE-NG Pro support and a read-only mode

Findings are from EVE-NG Professional 6.5.0-27, using reads only.

## R1. Console ports

**Finding.** `console` holds the console type (`telnet`, `vnc`), and the port is in `url`. Stopped nodes report port 0. Node ids repeat across labs, so the formula also gives nodes in different running labs the same port.

**Decision.** Read the port from `url`. Keep the formula only where the server's version shows it isn't Professional; an unknown version is refused.

**Alternative considered.** Checking the device prompt after connecting. Rejected: by then the session is already open on the wrong device.

## R2. Cached responses

**Finding.** The cache stored the decoded body with the original `content-encoding: gzip` header, so httpx tried to decompress it again.

**Decision.** Drop headers that describe the wire encoding before caching.

## R3. Virtual folders

**Finding.** `/Running` lists labs stored elsewhere. Each entry's `path` is its real location.

**Decision.** Use `path` when it is a full `.unl` path, then remove duplicates. No folder name is special-cased.

## R4. Startup configs

**Finding.** Professional rejects `GET .../configs` with HTTP 400. Its own web page reads them with `POST .../configs` and a body of `{"cfsid": <set id>}`. A node's `config` field is the set it boots from, and set 1 is the default. The response carries each full config in `configdata`.

**Decision.** Try the GET, and on a 400 use the POST with the node's own set. Remove `configdata` from summaries and report its length.

## R5. Read-only mode

**Finding.** `/api/list/roles` on the tested server returns only `admin`. Its license may be the reason; other editions weren't checked.

**Decision.** Enforce it in the server twice: hide the tools, and check each request against a list of known reads. The method alone isn't enough, since start, stop and wipe are GETs.

**Finding.** Lab paths were put into URLs unchecked, so `x.unl/nodes/1/wipe?` given to a read tool would form a wipe request. This is from reading the code and was not tried on a server.

**Decision.** Refuse `?`, `#`, `%`, backslashes, control characters, `..` segments and anything after `.unl/`.
