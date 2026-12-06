"""Spec 209 FR-031 (BDR-07): requester and approver must be vouched for by different managers."""


def second_manager(local, admin, password, name='manager2'):
    """Add, nominate and accept a second root policy manager; return its session cookie."""
    who = local.administer(admin, 'add', name=name, display='Second Manager', password=password, admin=True)['subject']
    revision = local.resource_policy(admin, {'action': 'read'})['revision']
    local.resource_policy(admin, {'action': 'nominate', 'revision': revision, 'target': who})
    cookie = local.authenticate(name, password)['cookie']
    local.resource_policy(cookie, {'action': 'accept', 'revision': revision + 1})
    return cookie
