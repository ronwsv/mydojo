/**
 * Evento personalizado no Umami (ex.: "pediu a política por e-mail").
 *
 * O script só é carregado nas páginas públicas (ver routes/+layout.svelte) e
 * roda com data-auto-track="false", que também desliga os atributos
 * data-umami-event: por isso o evento é disparado à mão. Sem o script
 * (bloqueador, página privada, dev) não faz nada.
 */
export function trackEvent(name: string, data?: Record<string, string | number | boolean>): void {
  if (typeof window === 'undefined') return;
  const umami = (window as { umami?: { track?: (n: string, d?: unknown) => void } }).umami;
  try {
    umami?.track?.(name, data);
  } catch {
    /* medição nunca pode quebrar a página */
  }
}
