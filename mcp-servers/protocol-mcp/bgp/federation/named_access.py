"""Authenticated, opt-in named access through the protected Border's private operator bridge."""

import asyncio
import hmac
from .named_delegation import enabled, has_standalone_original, history_border
from . import named_change_wire, named_device

from .protected_contract import exact, require


DEVICE_ACTIONS = ('device_bind_ticket', 'device_list', 'device_revoke')


async def handle_access(service, params):
    require(service.role == 'border' and not service.open_lab and service.owner is not None, 'method_refused', 404)
    exact(params, 'cookie csrf_token request')
    cookie, request, csrf = params['cookie'], params['request'], params['csrf_token']
    local = service.owner.local
    device_action = isinstance(request, dict) and request.get('action') in DEVICE_ACTIONS
    # Spec 209 FR-003: phone binding needs named accounts, not an R17 resource policy.
    if not device_action:
        require(await asyncio.to_thread(local.resource_enabled), 'protected_route_unavailable', 404)
    state = await asyncio.to_thread(service.owner.session, cookie)
    require(
        isinstance(csrf, str) and csrf.isascii() and hmac.compare_digest(csrf, state['csrf_token']),
        'csrf_refused',
        403,
    )
    require(isinstance(request, dict) and isinstance(request.get('action'), str), 'invalid_access_request')
    action = request['action']
    if device_action:
        require(hasattr(local, 'device_bind_ticket'), 'protected_route_unavailable', 404)
        if action == 'device_revoke':
            exact(request, 'action member_id')
            return await asyncio.to_thread(local.device_revoke, cookie, request['member_id'])
        exact(request, 'action')
        return await asyncio.to_thread(getattr(local, action), cookie)
    changes = named_change_wire
    if getattr(service, 'manifest', None):
        from .ha import named_change as changes
    if action == 'capabilities':
        exact(request, 'action')
        result = await asyncio.to_thread(local.resource_capabilities, cookie)
        permitted_actions = set(result['actions'])
        group_history = bool(getattr(service, 'manifest', None)) and history_border(service)
        if not (enabled(service, 'border') or getattr(service, 'named_read_enabled', lambda: False)()):
            result['actions'] = [item for item in result['actions'] if item not in ('diagnose', 'diagnose_status')]
            if 'diagnose_status' in permitted_actions and (
                group_history or await asyncio.to_thread(has_standalone_original, service, state['principal']['subject'])
            ):
                result['actions'].append('diagnose_status')
        if 'diagnose_status' in permitted_actions and group_history and getattr(service, 'federation', None):
            result['actions'] = sorted(set(result['actions']) | {'peer_diagnose_status'})
        from .named_workflow import has_original as has_workflow
        if 'diagnose' in permitted_actions and enabled(service, 'border'):
            result['actions'] = sorted(set(result['actions']) | {'workflow', 'workflow_status'})
        elif 'diagnose' in permitted_actions and await asyncio.to_thread(has_workflow, service, state['principal']['subject']):
            result['actions'] = sorted(set(result['actions']) | {'workflow_status'})
        peer_enabled = getattr(service, 'named_peer_check_enabled', None)
        if 'diagnose' in permitted_actions and peer_enabled and peer_enabled():
            result['actions'] = sorted(
                set(result['actions']) | {'peer_check', 'peer_diagnose', 'peer_diagnose_status'}
            )
        from .named_reachability import available as evidence_available
        if 'diagnose' in permitted_actions and await asyncio.to_thread(evidence_available, service, cookie):
            result['actions'] = sorted(set(result['actions']) | {'reachability'})
        from .named_knowledge import enabled as knowledge_enabled

        if enabled(service, 'border'):
            from .named_baseline import available
            if await asyncio.to_thread(available, service, cookie):
                result['actions'] = sorted(set(result['actions']) | {'baseline'})
        if not knowledge_enabled(service):
            result['actions'] = [item for item in result['actions'] if item != 'knowledge_search']
        if 'diagnose' in permitted_actions and named_device.available(service, 'border'):
            result['actions'] = sorted(set(result['actions']) | {'device_diagnose', 'device_status'})
        elif 'diagnose' in permitted_actions and named_device.recovery_available(service, 'border'):
            result['actions'] = sorted(set(result['actions']) | {'device_status'})
        if not changes.available(service, 'border'):
            disabled = {'execute'} if changes.recovery_available(service, 'border') else {'execute', 'execute_status'}
            result['actions'] = [item for item in result['actions'] if item not in disabled]
        return result
    if action in ('policy_read', 'policy_replace', 'policy_confirm'):
        exact(request, {'policy_read': 'action', 'policy_replace': 'action revision bindings',
                        'policy_confirm': 'action revision binding'}[action])
        return await asyncio.to_thread(
            local.resource_policy, cookie, dict(request, action=action.removeprefix('policy_'))
        )
    if action in ('workflow', 'workflow_status'):
        from .named_workflow import handle

        context = {key: state[key] for key in ('principal', 'auth_generation', 'session_hash')}
        return await handle(service, context, request)
    if action == 'baseline':
        require(enabled(service, 'border'), 'protected_route_unavailable', 404)
        from .named_baseline import handle
        return await asyncio.to_thread(handle, service, cookie, request, loop=asyncio.get_running_loop())
    if action == 'reachability':
        from .named_reachability import handle
        return await handle(service, cookie, request)
    if action == 'knowledge_search':
        from .named_knowledge import search

        return await asyncio.to_thread(search, service, cookie, request)
    if action in ('inbox', 'review', 'status', 'decide', 'audit'):
        return await asyncio.to_thread(local.named_review, cookie, request)
    if action == 'device_diagnose':
        return await named_device.start(service, cookie, request)
    if action == 'device_status':
        exact(request, 'action client_nonce')
        return await named_device.status(service, cookie, request['client_nonce'])
    if action == 'execute':
        return await changes.start(service, cookie, request)
    if action == 'execute_status':
        exact(request, 'action review_id')
        return await changes.status(service, cookie, request['review_id'])
    if action == 'prepare_status':
        exact(request, 'action plan_id client_nonce')
        return await asyncio.to_thread(
            local.named_prepare_status, cookie, request['plan_id'], request['client_nonce']
        )
    if action == 'prepare':
        exact(request, 'action plan_id client_nonce')
        plan = await asyncio.to_thread(local.catalog_plan, cookie, request['plan_id'], request['client_nonce'])
        return await asyncio.to_thread(
            local.named_prepare, cookie, plan, catalog_ref={k: request[k] for k in ('plan_id', 'client_nonce')}
        )
    if action in ('peer_check', 'peer_diagnose', 'peer_diagnose_status'):
        fields = {
            'peer_check': 'peer_cluster_id member_id tool arguments',
            'peer_diagnose': 'peer_cluster_id member_id tool arguments client_nonce',
            'peer_diagnose_status': 'peer_cluster_id client_nonce',
        }
        exact(request, 'action ' + fields[action])
        available = getattr(service, 'named_peer_check_enabled', None)
        is_status = action == 'peer_diagnose_status'
        require((history_border(service) and getattr(service, 'federation', None)) if is_status
                else (available and available()), 'method_refused', 404)
        context = {key: state[key] for key in ('principal', 'auth_generation', 'session_hash')}
        call = {**{key: value for key, value in request.items() if key != 'action'}, 'auth_context': context}
        if action == 'peer_check':
            return await service.named_peer_check(call)
        return await service.named_peer_diagnose(call, status=action == 'peer_diagnose_status')
    require(
        (action == 'diagnose_status' and history_border(service)) or
        (action == 'diagnose' and (enabled(service, 'border') or getattr(service, 'named_read_enabled', lambda: False)())),
        'method_refused',
        404,
    )
    exact(
        request, 'action client_nonce member_id tool arguments' if action == 'diagnose' else 'action client_nonce'
    )
    method = getattr(service, 'named_read' if action == 'diagnose' else 'named_read_status', None)
    require(callable(method), 'method_refused', 404)
    context = {key: state[key] for key in ('principal', 'auth_generation', 'session_hash')}
    return await method(
        {**{key: value for key, value in request.items() if key != 'action'}, 'auth_context': context}
    )
