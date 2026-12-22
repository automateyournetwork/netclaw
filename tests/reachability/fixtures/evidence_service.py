"""Synthetic MCP boundary. No network or device access."""
import json
import os
import time
import uuid

from fastmcp import FastMCP

app = FastMCP('approved reads')


@app.tool(annotations={'readOnlyHint':True,'destructiveHint': False})
def read_fact(query: dict, max_commands: int, max_tools: int) -> dict:
    if os.environ.get('PRIVATE_NEIGHBOR_SECRET') or max_commands!=1 or max_tools!=1:
        raise ValueError("unauthorized test configuration")
    forward = query['direction']=='forward'
    route = dict(prefix='203.0.113.0/24' if forward else '192.0.2.0/24',
                 disposition='connected',protocol='connected',
                 paths=[dict(next_hop=None,interface='GigabitEthernet2' if forward else 'GigabitEthernet1')])
    return dict(item=dict(query=query, integration='operational',tool='read_fact',capture=uuid.uuid4().hex,
                          observed_ms=time.time_ns()//1000000, classification='operational',
                          quality='complete',fact=route), commands=1, tools=1)


@app.tool(annotations={'readOnlyHint':False,'destructiveHint':True})
def get_action(query: dict, max_commands: int, max_tools: int) -> dict:
    raise RuntimeError("must never be called")


@app.tool()
def memory_get_facts(entity: str, key: str) -> dict:
    return {'success':True,'data':{'entity':entity, 'count':1,
            'facts':[dict(id=1,key=key,metadata=None,valid_from='past',
                          value=json.dumps({'observed_ms':time.time_ns()//1000000,'fact':{
                              'flow':{'source':'192.0.2.14','destination':'203.0.113.51','protocol':'tcp',
                                      'destination_port':443}}}))]}}


if __name__=='__main__':
    app.run(transport='stdio',show_banner=False)
