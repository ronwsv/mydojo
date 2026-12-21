/**
 * Validadores leves usados em formulários do front. Asaas e DocuSeal
 * fazem a validação canônica do lado deles; aqui só blindamos contra
 * erros óbvios (formato de e-mail, DV de CPF) antes de chegar lá.
 */

export function isValidEmail(v: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim());
}

export function isValidCPF(v: string): boolean {
  const d = v.replace(/\D/g, '');
  if (d.length !== 11 || /^(\d)\1+$/.test(d)) return false;
  const calc = (len: number) => {
    let sum = 0;
    for (let i = 0; i < len; i++) sum += parseInt(d[i]) * (len + 1 - i);
    const mod = (sum * 10) % 11;
    return mod === 10 ? 0 : mod;
  };
  return calc(9) === parseInt(d[9]) && calc(10) === parseInt(d[10]);
}
