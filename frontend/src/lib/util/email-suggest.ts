/**
 * Sugestão de correção de e-mail ("Você quis dizer fulano@gmail.com?").
 *
 * NÃO bloqueia nada: só aponta erro de digitação no domínio dos provedores
 * mais comuns (gmial.com, gmail.con, hotmial.com, outlok.com…). Quem barra
 * domínio inexistente/descartável é o backend (app/core/email_validation.py).
 */

const PROVIDERS = [
  'gmail.com',
  'hotmail.com',
  'outlook.com',
  'live.com',
  'yahoo.com',
  'yahoo.com.br',
  'icloud.com',
  'uol.com.br',
  'bol.com.br',
  'terra.com.br',
  'msn.com',
];

// Domínios reais que ficam a 1–2 letras de um provedor da lista: nunca sugerir
// troca para eles (ex.: mail.com → gmail.com seria errado).
const KNOWN_VALID = new Set([
  ...PROVIDERS,
  'mail.com', 'email.com', 'gmx.com', 'gmx.net', 'ymail.com', 'me.com', 'mac.com',
  'hotmail.com.br', 'outlook.com.br', 'live.com.br', 'globo.com', 'globomail.com',
  'ig.com.br', 'r7.com', 'zipmail.com.br', 'aol.com', 'proton.me', 'protonmail.com',
]);

/** Distância de edição com transposição de vizinhos (gmial ↔ gmail conta 1). */
function editDistance(a: string, b: string): number {
  const d: number[][] = Array.from({ length: a.length + 1 }, (_, i) =>
    Array.from({ length: b.length + 1 }, (_, j) => (i === 0 ? j : j === 0 ? i : 0)),
  );
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
      }
    }
  }
  return d[a.length][b.length];
}

/**
 * Retorna o e-mail corrigido (ex.: "fulano@gmail.com") ou null quando não há
 * sugestão. Só mexe no domínio; a parte antes do @ fica como foi digitada.
 */
export function suggestEmail(email: string): string | null {
  const value = email.trim();
  const at = value.lastIndexOf('@');
  if (at < 1 || at === value.length - 1) return null;
  const local = value.slice(0, at);
  const domain = value.slice(at + 1).toLowerCase();
  if (KNOWN_VALID.has(domain) || domain.length < 4) return null;

  // Domínio curto tolera 1 erro; a partir de 9 letras (gmail.com), 2.
  const maxDistance = domain.length >= 9 ? 2 : 1;
  let best: string | null = null;
  let bestDistance = maxDistance + 1;
  for (const provider of PROVIDERS) {
    // Mesma 1ª letra: evita sugerir hotmail.com para yopmail.com (descartável).
    if (domain[0] !== provider[0]) continue;
    const dist = editDistance(domain, provider);
    if (dist < bestDistance) {
      best = provider;
      bestDistance = dist;
    }
  }
  return best ? `${local}@${best}` : null;
}
