import { test } from 'node:test';
import assert from 'node:assert/strict';
import { layersFor } from './nexus-layers.js';

test('two transit ports stay distinct from a management neighbor', () => {
  const t = {
    adjacency: ['mgmt0', 'Eth1/3', 'Eth1/4'].map((local) => ({
      local,
      device: 'Other',
      protocols: ['LLDP'],
      remote: local,
    })),
    ospf: [
      { interface: 'Eth1/3', state: 'FULL' },
      { interface: 'Eth1/4', state: 'EXSTART' },
    ],
    nve: [{ ip: '192.0.2.6', paths: [{ interface: 'Eth1/3' }] }],
  };
  const result = layersFor('fabric', t, 'West');
  assert.equal(result.length, 3);
  assert.equal(result.filter((r) => r.active).length, 1);
  assert.equal(result.find((r) => r.port === 'mgmt0').name, 'Management');
  assert.match(result[0].note, /192\.0\.2\.6/);
});
test('an endpoint gateway must match the tenant and VNI', () => {
  const item = { location: 'local', vlan: '40', port: 'Eth1/9', ip: '192.0.2.2', vrf: 'a', vni: '2001' };
  const data = {
    l2: [item, { ...item, location: 'remote' }],
    gateways: [{ vrf: 'b', vni: '2001', ip: '192.0.2.1', state: 'up' }],
  };
  const rows = layersFor('hosts', data, 'West');
  assert.deepEqual(
    rows.map((r) => r.note),
    ['No matching SVI'],
  );
});
test('a VLAN view shows only observed roles', () => {
  const t = {
    tree: [
      { vlan: '8', local: true, state: 'FWD' },
      { vlan: '30', local: false, state: 'BLK' },
    ],
  };
  assert.equal(layersFor('stp', t, 'West', '30')[0].active, false);
  assert.equal(layersFor('stp', t, 'West', '102').length, 0);
  assert.deepEqual(layersFor('fabric', {}, 'West'), []);
});
