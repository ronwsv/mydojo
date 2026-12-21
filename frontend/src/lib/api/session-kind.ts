/**
 * Tipo de sessão ativa no painel /admin — fonte única da verdade.
 *
 * Vive em sessionStorage (não localStorage): cada aba do navegador tem o seu,
 * isolado. Isso impede o cruzamento super-admin <-> contador da plataforma
 * quando os dois perfis são abertos em abas diferentes do mesmo navegador.
 */
import { browser } from '$app/environment';

export type SessionKind = 'superadmin' | 'accountant';

const KIND_KEY = 'admin_kind';

export function getSessionKind(): SessionKind | null {
  if (!browser) return null;
  const v = sessionStorage.getItem(KIND_KEY);
  return v === 'superadmin' || v === 'accountant' ? v : null;
}

export function setSessionKind(kind: SessionKind | null): void {
  if (!browser) return;
  if (kind) {
    sessionStorage.setItem(KIND_KEY, kind);
  } else {
    sessionStorage.removeItem(KIND_KEY);
  }
}

/**
 * Tipo de sessão *reconciliado* com os tokens efetivamente presentes.
 *
 * O flag `admin_kind` sozinho não basta: ao duplicar uma aba o navegador
 * copia o sessionStorage inteiro, então o flag pode apontar para um perfil
 * cujos tokens não existem nesta aba. Esta função cruza o flag com a
 * presença real do refresh token de cada perfil e devolve apenas um kind
 * consistente — evita render do painel errado e loops de 401.
 *
 * Recebe os getters por parâmetro para não criar import circular com os
 * clients (que importam este módulo).
 */
export function resolveSessionKind(
  hasAdminToken: () => boolean,
  hasAccountantToken: () => boolean,
): SessionKind | null {
  if (!browser) return null;
  const flag = getSessionKind();
  const admin = hasAdminToken();
  const accountant = hasAccountantToken();

  // Flag coerente com tokens presentes: confia no flag.
  if (flag === 'accountant' && accountant) return 'accountant';
  if (flag === 'superadmin' && admin) return 'superadmin';

  // Flag divergente (aba duplicada / sessão expirada): usa o perfil que
  // de fato tem token. Se só um existe, é ele; se ambos/nenhum, é ambíguo.
  if (accountant && !admin) return 'accountant';
  if (admin && !accountant) return 'superadmin';
  return null;
}
