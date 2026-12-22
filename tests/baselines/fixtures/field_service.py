"""Real MCP wire tests over a static, synthetic inventory. No device access."""
import time
import uuid

from fastmcp import FastMCP

app = FastMCP('Field projections')


@app.tool(annotations={'readOnlyHint': True, 'destructiveHint': False})
def read_fields(query: dict, max_commands: int, max_tools: int) -> dict:
    if (max_tools != 1 or max_commands != 1 or query['resource'] != 'edge' or query['flow'] is not None
            or query['direction'] != 'resource' or query['tenant'] != 'blue' or query['vrf'] != 'BLUE'):
        raise ValueError('refused')
    values = {'ssh.version': 2, 'site': 'YOW', 'customer': 'ACME', 'vrf': 'BLUE',
              'allocated.peers': [], 'management.reachable': True}
    names = query['selectors']['fields']
    fact = {'values': {k:values[k] for k in names if k in values},
            'absent': sorted(k for k in names if k not in values)}
    return dict(item=dict(query=query, integration='trusted', tool='read_fields', capture=uuid.uuid4().hex,
                          observed_ms=time.time_ns()//1000000, quality='complete', fact=fact,
                          classification='operational' if query['capability']=='baseline.operational'
                          else 'configuration'), commands=1, tools=1)


if __name__=='__main__':
    app.run(transport='stdio',show_banner=False)
