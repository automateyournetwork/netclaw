// Directional evidence from this switch. Identity, adjacency and counters have distinct sources.
export function layersFor(mode, t, host, vlan) {
  if (mode === 'stp') {
    return (t.tree || [])
      .filter((r) => !vlan || String(r.vlan) === vlan)
      .map((r) => ({
        port: r.port,
        left: r.local ? 'Root · ' + host : 'Root · ' + (r.root || 'unknown'),
        name: 'VLAN ' + r.vlan,
        end: (r.role || 'No role') + ' · ' + (r.state || 'unknown'),
        note: 'Cost ' + (r.cost ?? '—'),
        active: r.state === 'FWD',
      }));
  }
  if (mode === 'hosts') {
    return (t.l2 || [])
      .filter((r) => r.location === 'local' && r.port)
      .map((r) => {
        const gw = (t.gateways || []).find((g) => g.vrf === r.vrf && g.vni === r.vni);
        return {
          port: r.port,
          left: r.ip,
          name: 'VLAN ' + r.vlan + ' · VNI ' + r.vni,
          end: r.vrf || 'Unknown VRF',
          note: gw ? 'Gateway ' + gw.ip + ' · ' + gw.state : 'No matching SVI',
          active: gw?.state?.toLowerCase() === 'up',
        };
      });
  }
  return (t.adjacency || [])
    .map((r) => {
      const physical = !/^mgmt|^management/i.test(r.local);
      const ospf = physical && (t.ospf || []).find((p) => p.interface === r.local);
      const isis = physical && (t.isis || []).find((p) => p.interface === r.local);
      const peers = physical
        ? (t.nve || []).filter((p) => p.paths?.some((x) => x.interface === r.local))
        : [];
      const status = [ospf && 'OSPF ' + ospf.state, isis && 'IS-IS L' + isis.level + ' ' + isis.state].filter(
        Boolean,
      );
      return {
        port: r.local,
        left: host,
        name: status.join(' · ') || (physical ? 'Discovery only' : 'Management'),
        end: r.device + ' · ' + r.remote,
        note: [r.protocols.join(' + '), peers.length ? 'VTEP ' + peers.map((p) => p.ip).join(', ') : '']
          .filter(Boolean)
          .join(' · '),
        active:
          !!(ospf || isis) &&
          (!ospf || ospf.state === 'FULL') &&
          (!isis || isis.state.toUpperCase() === 'UP'),
      };
    })
    .sort((a, b) => Number(b.active) - Number(a.active));
}
