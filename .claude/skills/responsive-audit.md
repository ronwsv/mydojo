---
name: Responsive Audit
description: Audita responsividade de uma página/componente Svelte antes do PR usando os 4 viewports padrão do projeto e o checklist de padrões já estabelecidos
---

## Responsive Audit

Auditoria de responsividade orientada por **padrões já estabelecidos no projeto** — cada item da checklist abaixo refere a um bug real corrigido em PRs anteriores. O objetivo é não reincidir.

### Quando usar

- Antes de abrir PR que mexe em UI (`.svelte`, classes Tailwind).
- Quando o usuário reporta "tá quebrado no celular".
- Como passo final do fluxo de `code-review` em PRs de frontend.

### Steps

1. **Identifica o alvo.** Pergunte ao usuário qual arquivo/rota auditar; ou infira do diff atual:
   ```bash
   rtk git diff --name-only master... | grep -E '\.svelte$|\.css$'
   ```

2. **Lê a árvore visual.** Para cada arquivo, identifique:
   - Container raiz (`<div class="...">`) e suas classes responsivas.
   - Estruturas de tabs (`flex border-b`), cards, modais, headers com botões.
   - Inputs, tabelas, imagens.

3. **Aplica os 4 viewports padrão** mentalmente (ou via DevTools quando o usuário pedir prova visual):
   - **412 × 915** — Galaxy S20 portrait (mobile principal).
   - **914 × 412** — Galaxy A51 landscape (`md:` ATIVA com altura curta — fonte recorrente de bugs de scroll).
   - **430 × 932** — iPhone 14 Pro Max.
   - **1280 × 800** — desktop padrão.

4. **Roda a checklist abaixo** e marca cada finding com severidade.

### Anti-padrões a procurar (cada um já causou bug real)

- **Tabs / barra horizontal de botões sem `overflow-x-auto`** + `shrink-0 whitespace-nowrap` nas tabs. *Bug-fonte: /app/site e /app/settings cortavam a última tab em portrait.*
- **Header de página `flex items-center justify-between` sem `flex-wrap`** quando tem título longo + cluster de botões. Adicionar `flex-wrap gap-3` + `min-w-0 flex-1 truncate` no bloco do título.
- **Tabela com `min-w-[Xpx]` onde X > 440px**. Reduzir para 440 e mover colunas auxiliares para `hidden lg:table-cell`. *Bug-fonte: /app/financial e /app/students forçavam scroll em portrait.*
- **`h-full` / `h-screen` / `overflow-hidden` em mobile sem gate `md:`**. Trava o body em landscape. Padrão correto: `md:h-full md:overflow-hidden`. *Bug-fonte: múltiplos PRs no shell e em /app/students.*
- **Modal sem o padrão estabelecido PR #52**: `flex h-[100dvh] w-full flex-col overflow-hidden bg-white sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl`, header/footer com `flex-shrink-0` e body com `flex-1 overflow-y-auto`.
- **Filtros (search + selects) em `flex` sem `flex-wrap`**. Em <sm vazam. Padrão: search vira `w-full sm:flex-1`; selects ganham `flex-1 sm:flex-none`.
- **`text-3xl` em headline mobile sem `sm:text-xl`**. Quebra em 3 linhas em portrait.
- **`hidden md:flex` ou `hidden md:block` sem alternativa mobile**. Conteúdo some em <md.
- **Stats / badges escondidos com `hidden ... sm:flex`** quando o caso de uso pede visibilidade em mobile. *Bug-fonte: financial stats.*

### O que VERIFICAR (positivo)

- `<input type="text">` longos dentro de container flex → tem `min-w-0` no pai.
- Tabela → wrapper `overflow-x-auto` no nível certo (não no `<tr>`).
- Imagens → `max-w-full h-auto` ou `object-cover` com aspecto explícito.
- Cards com badges/ações → o conteúdo trunca, badge não corta.
- Sidebar mobile em `fixed inset-y-0` (não no flow do flex do shell).
- Slot wrapper do `app/+layout.svelte` mantém `p-6 md:flex-1 md:overflow-y-auto` (sem mexer).

### Comandos auxiliares

```bash
# Type-check antes/depois — esperado 13/0 (pré-existentes/novos).
rtk docker compose exec -T frontend npx svelte-check --tsconfig ./tsconfig.json --threshold error

# SSR smoke das rotas afetadas.
for r in <rotas>; do
  code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5174/app/$r)
  echo "$r → $code"
done
```

### Output Format

Relatório markdown curto, cada finding como:

```
[SEVERIDADE] file:line — sintoma em <15 palavras
  Fix: <ajuste mínimo de classe Tailwind>
```

Severidades:
- **BLOCKING** — visivelmente quebrado no viewport mais comum (412 × 915).
- **MAJOR** — funciona mas vaza/corta em ≥1 viewport.
- **MINOR** — cosmético, não afeta usabilidade.

Encerre com:
- Lista de rotas a smoke-testar manualmente.
- Recomendação de merge / hold.

### Princípios

- **Não aplique código** — só audita. Decisão de mudar fica com o autor do PR.
- **Cite o bug-fonte** quando aplicável — referência reforça por que o padrão existe.
- **Curto e específico.** Máximo 400 palavras de relatório.
- **Sem repetir o óbvio.** Se a tela já segue o padrão correto, escreva "✅ padrão aplicado" e siga.
