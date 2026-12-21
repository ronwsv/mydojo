# Matriz de permissões (RBAC) — Bazarof

> Fonte da verdade: o código. Guardas em [`backend/app/api/deps.py`](../backend/app/api/deps.py)
> (`OwnerOrAdmin`, `FinancialReader`, `StaffUser`) e dependência por router em
> [`backend/app/api/v1/router.py`](../backend/app/api/v1/router.py) (`_STAFF`).
> O menu do frontend (`routes/app/+layout.svelte`) só **esconde**; quem autoriza é a API.
> **Ao mudar um guarda, atualize esta tabela no mesmo PR.** Última revisão: 04/11/2026.

## Papéis

| Papel | Quem é |
|---|---|
| `OWNER` | Dono da escola. Acesso total, inclusive billing e publicar o site. |
| `ADMIN` | Administrador. Igual ao dono, exceto billing, publicar o site e gerir outros admins. |
| `TEACHER` | Professor. Só as próprias aulas/disponibilidade; lê alunos, contratos e CRM. |
| `ACCOUNTANT` | Contador. **Só leitura do financeiro**; não conta no limite de usuários do plano. |
| Aluno | Portal do aluno (`student_access`, entidade `Student`). Só os próprios dados. |
| `SUPERADMIN` | Dono da plataforma; `tenant_id = NULL`, atua entre escolas. |

## Matriz da escola

`R` = lê · `W` = cria/edita/exclui · `—` = 403

| Módulo | OWNER | ADMIN | TEACHER | ACCOUNTANT |
|---|---|---|---|---|
| Dashboard | R (com financeiro) | R (com financeiro) | R só das próprias aulas, sem financeiro | — |
| Alunos | R W | R W | R + notas/materiais; não cadastra, não edita | — |
| Agenda | R W | R W | R W só das próprias aulas | — |
| CRM | R W | R W | R | — |
| Notificações / comunicados | R W | R W | lembretes das próprias aulas | — |
| Contratos | R W (+ enviar/cancelar) | R W (+ enviar/cancelar) | R (⚠ de todos) | — |
| Certificados | R W | R W | R + emitir (⚠ ver abaixo) | — |
| IA — feedbacks | R W | R W | só as próprias aulas | — |
| Relatórios | R | R | — | — |
| **Cobranças** (lista, detalhe, resumo, inadimplentes) | R W | R W | — | **R** |
| **Despesas, recorrentes, fluxo de caixa** | R W | R W | — | **R** |
| Controladoria (DRE) | R | R | — | R |
| Relatório entradas/saídas (`/financial/report`) | R | R | — | — |
| Configurações da escola / Asaas | R W | R W | — | — |
| Usuários da equipe | cria/gerencia ADMIN, TEACHER, ACCOUNTANT | cria/gerencia só TEACHER | só o próprio | só o próprio |
| **Assinatura (upgrade de plano)** | **W** | — | — | — |
| Site vitrine: editar | R W | R W | — | — |
| Site vitrine: **publicar/despublicar** | **W** | — | — | — |
| Suporte | R W | R W | R W | R W |
| Perfil e MFA próprios | sim | sim | sim | sim |

## Como é imposto

- **Routers inteiros sem contador:** `students`, `schedule`, `dashboard`, `notifications`, `reports`,
  `ai_feedback` e `crm` têm `dependencies=_STAFF` no `router.py` (OWNER/ADMIN/TEACHER).
- **Contratos e certificados:** têm rota pública (webhook DocuSeal e link por `share_token`), então
  trocam `CurrentUser` por `StaffUser` rota a rota.
- **Financeiro:** leituras usam `FinancialReader` (OWNER/ADMIN/ACCOUNTANT); escritas usam `OwnerOrAdmin`.
- **Billing:** `POST /subscription/upgrade` checa `role == OWNER` dentro da função.
- Testes: `tests/integration/test_rbac_contador_integration.py`,
  `test_financial_permissions_integration.py`, `test_expenses_cashflow_integration.py`.

## Pontos em aberto (decidir regra de negócio)

1. ⚠ **Professor lê todos os contratos da escola**, não só os dos próprios alunos.
2. ⚠ **Certificados:** a API deixa o professor emitir/listar, mas o menu os esconde dele. Escolher um lado.
3. **Contador ainda alcança rotas de `site_content`, `tenants` e `users` que só exigem login** (menu as esconde).
   `tenants/me` e perfil próprio precisam continuar abertos; o resto pode ganhar guarda.
4. **Auditoria:** mudança de papel e concessão a contador não são registradas com autor
   (`core/security_log.py` cobre só login/MFA/honeypot).
5. **MFA é opcional** para todos os papéis da escola.
