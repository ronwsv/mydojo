/**
 * Validação dos campos exigidos pra criar cliente Asaas e emitir cobrança.
 *
 * Usado nos 3 fluxos de cadastro do aluno (auto-cadastro público pelo link,
 * StudentForm standalone do painel, e wizard de Nova Matrícula) — manter a
 * regra centralizada evita drift entre eles.
 *
 * Por que esses campos: o Asaas exige cpfCnpj + email + postalCode +
 * addressNumber + addressStreet + city + state pra criar cobrança via boleto
 * ou PIX. Sem isso, o customer Asaas é criado incompleto e a cobrança falha.
 */
import { isValidCPF, isValidEmail } from './validators';

export interface BillingFields {
  email: string;
  cpf: string;
  address_zip: string;
  address_street: string;
  address_number: string;
  address_neighborhood: string;
  address_city: string;
  address_state: string;
}

export function isBillingValid(f: Partial<BillingFields>): boolean {
  return isValidEmail(f.email ?? '')
      && isValidCPF(f.cpf ?? '')
      && (f.address_zip ?? '').replace(/\D/g, '').length === 8
      && (f.address_street ?? '').trim().length > 0
      && (f.address_number ?? '').trim().length > 0
      && (f.address_neighborhood ?? '').trim().length > 0
      && (f.address_city ?? '').trim().length > 0
      && (f.address_state ?? '').length === 2;
}
