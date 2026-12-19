// Spec 252: the user's own private notes on the Border. Granted explicitly; writes only to their namespace.
export const MEMORY_TOOLS = { none: [], read: ['memory_get'], write: ['memory_get', 'memory_put'] };

export function withMemory(tools, resources, memory) {
  const personal = MEMORY_TOOLS[memory] || [];
  return { tools: [...tools, ...personal].sort(), resources: personal.length ? [...resources, 'memory'].sort() : [...resources] };
}
