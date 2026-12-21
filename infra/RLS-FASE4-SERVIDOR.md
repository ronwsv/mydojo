# RLS fase 4 no servidor — ligar o isolamento por escola, em ondas

> Plano: [docs/plano-rls.md](../docs/plano-rls.md). Pré-requisito: a fase 1 já está no servidor e
> observada por 2–3 dias ([RLS-FASE1-SERVIDOR.md](RLS-FASE1-SERVIDOR.md)): API, worker e beat conectados
> como `bazarof_app`.
>
> **O que muda:** cada tabela ligada passa a devolver ao app só as linhas da escola do usuário logado.
> Se um endpoint esquecer o filtro de escola, o banco impede o vazamento.
>
> **Risco principal:** RLS **não dá erro ao ler** — um caminho que esqueci de marcar com bypass simplesmente
> enxerga lista vazia. Por isso ligamos em ondas pequenas e conferimos depois de cada uma.
> **Rollback:** `rls_toggle off <tabelas>` — instantâneo, sem reiniciar nada.

## Ferramenta

Roda como dono (usa `MIGRATION_DATABASE_URL`), dentro do container do backend:

```bash
docker compose exec backend python -m app.scripts.rls_toggle status
docker compose exec backend python -m app.scripts.rls_toggle on  <tabela> [<tabela> ...]
docker compose exec backend python -m app.scripts.rls_toggle off <tabela> [<tabela> ...]
```

Só aceita as 25 tabelas com `tenant_id`; nome errado é recusado. Ligar e desligar são idempotentes.

## Ondas (uma por vez; observe antes da próxima)

| Onda | Tabelas | Por que nessa ordem |
|---|---|---|
| 1 | `invoices` `expenses` `recurring_expenses` `students` | núcleo financeiro e de alunos; é onde o isolamento mais importa e onde o ensaio de dev teve mais dados |
| 2 | `lessons` `availability_slots` `time_blocks` `student_notes` `student_materials` `contracts` `contract_modalities` `certificates` `leads` | agenda, contratos, CRM. `certificates` tem link público por `share_token` (usa bypass) |
| 3 | `notification_logs` `tenant_notification_configs` `site_contents` `site_posts` `site_services` `site_testimonials` `contact_messages` `support_tickets` | site público (bypass) e notificações. `tenant_notification_configs` mantém templates globais (`tenant_id` nulo) legíveis por todas as escolas |
| 4 | `users` `webhook_logs` `platform_payments` `accountant_tenant_access` | as mais sensíveis: login, webhooks e plataforma. Só depois de 1–3 estáveis |

Intervalo sugerido entre ondas: **2 dias úteis** (a onda 1 pode ficar 1 semana: é a que mais pesa).

## Antes de cada onda

- [ ] Backup do dia existe (`/var/www/backups/auto`).
- [ ] Horário de pouco uso. Não precisa de janela de indisponibilidade (nada reinicia), mas evite hora de aula.
- [ ] Alerta de erro 500 ativo (e-mail chega no `bazaroftech@gmail.com`); sem 500 novo nas últimas horas.
- [ ] Anote o `status` atual e os totais (próximo bloco).

## Ligar (exemplo: onda 1)

```bash
docker compose exec backend python -m app.scripts.rls_toggle on invoices expenses recurring_expenses students
```

## Conferir logo depois (5 min)

**1. Contagem por escola bate com o total.** Para cada escola `<ID>` (peça uma escola real e a de demonstração):

```bash
# total real, como dono (ignora RLS):
docker compose exec db psql -U bizcore -d bizcore_db -Atc "select count(*) from invoices where tenant_id=<ID>"

# o que o app enxerga com o contexto da escola (deve ser IGUAL):
docker compose exec -T -e PGPASSWORD='<SENHA_APP>' db psql -U bazarof_app -d bizcore_db -Atc \
  "begin; select set_config('app.tenant_id','<ID>',true); select count(*) from invoices; rollback;" | sed -n 3p

# sem contexto (deve ser 0 — falha fechada):
docker compose exec -T -e PGPASSWORD='<SENHA_APP>' db psql -U bazarof_app -d bizcore_db -Atc "select count(*) from invoices"
```

**2. Logs sem erro de política:**

```bash
docker compose logs backend --since 10m | grep -iE "row-level security|permission denied|Erro não tratado"
docker compose logs worker  --since 10m | grep -iE "row-level security|permission denied|Traceback"
```
Esperado: nenhuma linha. `new row violates row-level security policy` = alguma escrita foi feita fora do
contexto certo → rollback e me avise com a rota.

**3. Teste de usuário (você, com a escola de demonstração e depois com uma escola real):**

| Onda | O que abrir |
|---|---|
| 1 | Alunos (lista e ficha), Financeiro: faturas, despesas, fluxo de caixa; criar e apagar uma despesa de teste; Dashboard |
| 2 | Agenda (semana, marcar aula), Contratos, Certificados, CRM |
| 3 | Site público da escola, formulário de contato, Notificações, Suporte (abrir ticket) |
| 4 | Login (dono, professor, contador), aluno no portal, super-admin, webhook de pagamento Asaas (pagar uma cobrança de teste) |

Se qualquer lista que devia ter dados aparecer **vazia**, é o sinal clássico de caminho sem contexto: rollback
da onda e anotar rota e escola.

**4. Worker:** no horário seguinte das tasks (ver `docker compose logs beat`), conferir que `mark_overdue_invoices`,
lembretes de cobrança e sync com o Asaas continuam processando as mesmas quantidades de antes.

## Rollback

```bash
docker compose exec backend python -m app.scripts.rls_toggle off invoices expenses recurring_expenses students
docker compose exec backend python -m app.scripts.rls_toggle status
```

Instantâneo, sem reiniciar, sem perda de dados (RLS só filtra; não altera linhas). Depois do rollback, me passe
a rota e a escola afetadas; a correção normalmente é marcar o caminho com `system_session()`/bypass ou narrowing.

## Cuidados específicos

- **Onda 4 / `users`:** o login busca o usuário por e-mail antes de saber a escola, usando a sessão padrão (bypass).
  Se o login quebrar, desligue `users` primeiro.
- **Onda 4 / `webhook_logs`:** tem `tenant_id` nulo (webhook sem escola identificada); webhooks usam bypass.
- **Escola nova (signup público)** cria escola e dono no mesmo request, em bypass — testar um cadastro na onda 4.
- **Migrações/startup** rodam como `bizcore` (dono, superuser) e **não são afetadas** por RLS.
- O Umami fica em outro banco e não tem relação.

## Meta final

- [ ] Onda 1 ligada e estável há 1 semana · [ ] Onda 2 · [ ] Onda 3 · [ ] Onda 4
- [ ] Atualizar o pilar 5 do [checklist](../checklist-maturidade-bazarof.md) de ❌ para ✅ (ou 🟡 se restarem caminhos públicos em bypass)
- [ ] Fase seguinte (opcional): restringir também as rotas públicas (site, signup, webhooks) a contexto mínimo
