// Spec 252: the user's own private notes on the Border. Granted explicitly; writes only to their namespace.
export const MEMORY_TOOLS = { none: [], read: ['memory_get'], write: ['memory_get', 'memory_put'] };

export function withMemory(tools, resources, memory) {
  const personal = MEMORY_TOOLS[memory] || [];
  return { tools: [...tools, ...personal].sort(), resources: personal.length ? [...resources, 'memory'].sort() : [...resources] };
}

// Spec 253: sub-agents. Granted explicitly; a sub-agent runs as the same user, grant and budget.
export function withDelegation(scope, enabled) {
  if (!enabled) return scope;
  return { tools: [...scope.tools, 'delegate_task'].sort(), resources: [...scope.resources, 'subagent'].sort() };
}

export const subagentReference = id => ({ client_nonce: `subagent:${id}`, label: `Sub-agent ${id.slice(0, 8)}`, operation_id: id });
