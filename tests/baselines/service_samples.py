from copy import deepcopy
from samples import EDGE, NOW, RULE, baseline, observation
from baselines.policy import revision

CONVENTION={'separator':'-', 'parts':[
    {'field':'customer','min':3,'max':6,'chars':'upper'},
    {'literal':'VPN'}, {'field':'site','chars':'upper','min':3,'max':3},
    {'field':'role','values':['PRI','SEC'], 'optional':True},
    {'literal':'BGP', 'when':{'routing':'bgp'}}]}
SERVICE={'id':'vpn','aliases':['site-to-site vpn','vpn'],
    'parameters':[
        {'id':'customer','type':'label','inventory':'customer','required':True},
        {'id':'site','type':'label','inventory':'site','required':True},
        {'id':'vrf','type':'label','inventory':'vrf','required':True},
        {'id':'role','type':'enum','choices':['PRI','SEC'],'default':'PRI'},
        {'id':'peer','type':'ipv4','required':True},
        {'id':'networks','type':'prefixes','required':True},
        {'id':'routing','type':'enum','choices':['static','bgp'],'required':True},
        {'id':'asn','type':'asn','required':True,'when':{'routing':'bgp'}}],
    'outputs':{'vpn.peer':'peer','vpn.remote':'networks','vpn.vrf':'vrf','vpn.routing':'routing','vpn.asn':'asn'},
    'names_for':{'vpn.description':'tunnel'},
    'unique':{'vpn.peer':'allocated.peers'},
    'depends':['management.reachable'],
    'verify':['Read the tunnel state','Verify return routing'],
    'rollback':['Restore the reviewed previous configuration']}
ANSWERS={'peer':'198.51.100.2','networks':['192.0.2.0/24'],'routing':'static'}
FACTS={'allocated.peers':['203.0.113.3'],'management.reachable':True,'ssh.version':2}
QUESTION='Create a new site-to-site VPN for customer ACME'


def policy(service=None):
    spec=deepcopy(SERVICE if service is None else service)
    rule=dict(RULE, id='naming', fact='vpn.description', op='name',value='tunnel')
    return {'id':'engineering','scope':{},'rules':[RULE,rule],
            'names':{'tunnel':CONVENTION},'services':[spec]}


def version(service=None):
    return revision(policy(service),'blue')


def data(**changes):
    return observation(**dict({'facts':FACTS,'covered':[*SERVICE['outputs'],'vpn.description']},**changes))
