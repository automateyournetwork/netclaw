// Test-only preload (spec 209 T009b): records every Express route the HUD
// mounts, so the route-inventory test drives the real table, not a copy.
// Loaded with `node --require` only by route-inventory.test.js.
'use strict';
const fs = require('node:fs');
const http = require('node:http');
const express = require('express');
const out = process.env.NETCLAW_ROUTE_DUMP;
const listen = http.Server.prototype.listen;

// Routers mounted inside closures (protected operations, mobile enrollment)
// are invisible from app._router.stack, so record every Route ever created.
const created = [];
const proto = Object.getPrototypeOf(express.Router());
const route = proto.route;
proto.route = function recorded(p) { const r = route.call(this, p); created.push(r); return r; };

function prefixes(layer) {
  const source = layer.regexp && layer.regexp.source;
  if (!source || layer.regexp.fast_slash) return [];
  return source.split(/\|(?=\^)/).map(part => {
    const m = /^\^((?:\\\/[A-Za-z0-9_.-]+)+)\\\/\?\(\?=\\\/\|\$\)$/i.exec(part);
    return m ? m[1].replace(/\\\//g, '/') : `<regexp:${part}>`;
  });
}

function routesOf(list) {
  const routes = [];
  for (const r of list) {
    const paths = Array.isArray(r.path) ? r.path : [r.path];
    for (const p of paths) for (const method of Object.keys(r.methods)) {
      for (const verb of method === '_all' ? ['GET', 'POST'] : [method.toUpperCase()]) routes.push({ method: verb, path: p instanceof RegExp ? `<regexp:${p.source}>` : p });
    }
  }
  return routes;
}

function mountsOf(stack) {
  return stack.filter(layer => !layer.route).flatMap(prefixes);
}
module.exports = { created, routesOf };

http.Server.prototype.listen = function patched(...args) {
  const app = this.listeners('request').find(fn => fn && fn._router);
  if (out && app) {
    this.once('listening', () => setImmediate(() => {
      const routes = routesOf(created), mounts = mountsOf(app._router.stack);
      fs.writeFileSync(out, JSON.stringify({ routes, mounts }), { mode: 0o600 });
    }));
  }
  return listen.apply(this, args);
};
