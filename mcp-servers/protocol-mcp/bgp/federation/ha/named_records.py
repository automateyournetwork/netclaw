"""Bounded, quorum-backed reservations for named diagnostic operations."""

import asyncio

from .. import protected_contract as c
from .config import check

COUNT = 'identity/named-peer/count'


def key(side, operation):
    c.uuid_field(operation)
    return 'identity/named-peer/' + side + '/' + operation


async def lookup(identity, path):
    return await asyncio.to_thread(identity._run, [path], lambda rows: ({}, rows[path], None))


async def create(identity, path, record):
    def once(rows):
        old = rows[path]
        if old:
            return {}, (False, old), None
        count = rows[COUNT] or 0
        check(count < identity.manifest.limits['max_operations'], 'named_peer_capacity', 503)
        return {path: record, COUNT: count + 1}, (True, record), None

    return await asyncio.to_thread(identity._run, [path, COUNT], once)
