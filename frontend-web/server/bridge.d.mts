export interface BridgeCache {
  get(key: string): Promise<unknown>;
  set(key: string, value: unknown, options: { ttl: number }): unknown;
  delete(key: string): unknown;
}
export function validUpstream(value: unknown): boolean;
export function createBridge(options: {
  cache: BridgeCache;
  secret?: string;
  fetcher?: typeof fetch;
}): (request: Request) => Promise<Response>;
