/**
 * Toast store mínimo (sem libs externas).
 *
 * Uso:
 *   import { toast } from '$lib/stores/toast';
 *   toast.success('Status atualizado');
 *   toast.error('Falha ao consultar Asaas');
 *   toast.info('Sem mudanças');
 *
 * Renderizado por <ToastHost> no layout `/app`. Cada toast some sozinho
 * em ~4s, mas o usuário pode clicar X pra dispensar antes.
 */
import { writable } from 'svelte/store';

export type ToastKind = 'success' | 'error' | 'info';

export interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

const _store = writable<ToastItem[]>([]);
let _nextId = 1;

function _push(kind: ToastKind, message: string, duration = 4000): number {
  const id = _nextId++;
  _store.update((list) => [...list, { id, kind, message }]);
  if (duration > 0) {
    setTimeout(() => dismiss(id), duration);
  }
  return id;
}

export function dismiss(id: number): void {
  _store.update((list) => list.filter((t) => t.id !== id));
}

export const toast = {
  subscribe: _store.subscribe,
  success: (msg: string, duration?: number) => _push('success', msg, duration),
  error: (msg: string, duration?: number) => _push('error', msg, duration ?? 6000),
  info: (msg: string, duration?: number) => _push('info', msg, duration),
  dismiss,
};
