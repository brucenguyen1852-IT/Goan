/**
 * Bộ quản lý trạng thái tối giản, cùng cách dùng với zustand (`create(fn)` → hook có
 * `getState`). Tự viết để không kéo theo bản ESM của zustand — bản đó dùng `import.meta`,
 * làm app trắng trang khi chạy trên trình duyệt.
 */
import { useSyncExternalStore } from "react";

type Setter<T> = (patch: Partial<T> | ((s: T) => Partial<T>)) => void;
type Get<T> = () => T;

export interface StoreHook<T> {
  (): T;
  <U>(selector: (s: T) => U): U;
  getState: Get<T>;
  setState: Setter<T>;
  subscribe: (fn: () => void) => () => void;
}

export function create<T extends object>(init: (set: Setter<T>, get: Get<T>) => T): StoreHook<T> {
  let state: T;
  const listeners = new Set<() => void>();
  const get: Get<T> = () => state;
  const set: Setter<T> = (patch) => {
    const next = typeof patch === "function" ? patch(state) : patch;
    state = { ...state, ...next };
    listeners.forEach((l) => l());
  };
  state = init(set, get);
  const subscribe = (fn: () => void) => {
    listeners.add(fn);
    return () => listeners.delete(fn);
  };
  function useStore<U>(selector?: (s: T) => U): T | U {
    const snap = () => (selector ? selector(state) : state);
    return useSyncExternalStore(subscribe, snap, snap);
  }
  return Object.assign(useStore, { getState: get, setState: set, subscribe }) as StoreHook<T>;
}
