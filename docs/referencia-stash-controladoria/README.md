# Referência: controladoria do stash "trabalho-sessao-servidor" (28/04/2026)

Código que ficou num `git stash` no servidor e nunca foi commitado. A
controladoria em produção foi reimplementada depois
(`backend/app/api/v1/endpoints/controllership.py`), então estes arquivos
**não são importados por nada**. Estão aqui só como ponto de partida para o
fluxo de caixa projetado:

- `dre.py`: service com `compute_dre`, `compute_monthly_dre` e
  `compute_cash_flow` (fluxo de caixa REALIZADO, diário). Usa
  `_period_dt_bounds` para não perder o último dia do período.
- `test_dre.py`: 318 linhas de testes (SQLite em memória, isolamento entre
  tenants, período vazio, margem com receita zero). A controladoria atual não
  tem testes. Adapte ao código atual em vez de copiar.
- `schemas_controllership.py`: schemas da época (inclui `CashFlowResponse`).

Apague esta pasta quando a feature estiver pronta.
