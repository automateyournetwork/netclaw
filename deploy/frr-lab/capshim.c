/* IOx will not grant CAP_SYS_ADMIN (spec 9000). FRR asks for it at start-up and exits if cap_set_proc() fails.
 * The daemons run as root with the capabilities IOx does grant (net_admin, net_raw, net_bind_service), which is all
 * zebra/bgpd/ospfd/isisd need here (no network namespaces). This preload makes the capability request a no-op. */
int cap_set_proc(void *caps) { (void)caps; return 0; }
