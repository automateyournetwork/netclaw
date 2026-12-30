# Research

Observed on vEOS-lab 4.33.1.1F. Other releases and platforms were not checked.

| Question | Finding | Decision |
|---|---|---|
| Container engine | The `container-manager` CLI exists but reports `DOCKER_NOT_INSTALLED`. Podman 4.8.1 is in the image. | Run Podman from an EOS `daemon`. |
| Storage | The root filesystem is a small RAM disk. | Keep the image store and data on `/mnt/flash`. |
| Structured output | Most `show` commands answer in JSON over eAPI. | No text scraping for the fabric view. |
| Collector credential | eAPI on the local unix socket needs none for root. | The collector stores no password. |
| Privilege | `show privilege` without `enable` returns the login's own level. Without an enable secret, any login can `enable`. | Never send `enable` for a person. Document the enable secret. |
| Atomic change | Configuration sessions commit all lines or none. | One session per change, aborted on failure. |
| Reachability | The default control-plane ACL drops the dashboard port in the management VRF. | Document an explicit ACL. The operator applies it. |
| Stopping | The container outlives a killed `podman run`. | A watcher removes exactly the container its parent started. |
| VNI state | Mapping a VLAN adds a row to `show vxlan vni`. | Leave that list out of the before-and-after guard. |
| VRF defaults | EOS prints `no ip routing vrf X` for each new VRF. | Not a dependency. |

**Alternative considered:** a separate `eos` application. Rejected, because the fabric model, ledger and page would drift apart.
