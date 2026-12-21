# Como conectar o Asaas ao Bazarof (criar a chave de API)

Para o Bazarof gerar cobranças (Pix, boleto, cartão) e dar baixa automática nos pagamentos, ele precisa de uma **chave de API** da sua conta Asaas. É uma "senha de acesso" que você cria no Asaas e cola uma vez no Bazarof. Leva uns 5 minutos.

> **Antes de começar:** você precisa de uma conta Asaas **aprovada** (cadastro e documentos concluídos). Ainda não tem? Crie em asaas.com e conclua a verificação primeiro.

---

## Parte 1 — Criar a chave no Asaas

1. Entre na sua conta em **asaas.com**.
2. Clique no seu **nome/ícone no canto superior direito** e abra **Integrações** (em alguns layouts: **Configurações → Integrações**).
3. Abra a aba **Chaves de API** e clique em **Gerar nova chave de API**.
4. Dê um nome, por exemplo `Bazarof`.
5. O Asaas vai pedir uma **confirmação de segurança** (código por e-mail, SMS ou aplicativo). Informe o código.
6. A chave aparece na tela, começando com `$aact_...`. **Copie agora.**
   - ⚠️ **Ela só é mostrada uma vez.** Se fechar a tela sem copiar, é preciso gerar outra.
   - Copie a chave inteira, com o `$` do começo e sem espaços antes ou depois.

> **Cuidado:** a chave dá acesso à sua conta. Não envie por e-mail, WhatsApp nem print. Cole só dentro do Bazarof.

## Parte 2 — Colar a chave no Bazarof

1. No Bazarof, abra **Configurações → Financeiro** (menu lateral).
2. Em **Conectar conta Asaas**, escolha o **Ambiente**:
   - **Sandbox (testes):** conta de teste do Asaas, sem dinheiro real. Use para experimentar. A chave de sandbox vem do ambiente de testes do Asaas (sandbox.asaas.com), que é uma conta separada.
   - **Produção:** a sua conta real. Use esta para cobrar alunos de verdade, com a chave que você criou na Parte 1.
3. Cole a chave no campo **Chave de API**.
4. Clique em **Conectar e testar**.
5. Se der certo, aparece **"Conta Asaas conectada e webhook configurado automaticamente!"**. Pronto.

## Parte 3 — Conferir

- Na mesma tela, o cartão **Webhook do Asaas** deve aparecer **verde**. É ele que avisa o Bazarof quando um aluno paga.
- Teste: gere uma cobrança pequena para você mesmo (ou um aluno de teste) e confira se ela aparece no Financeiro do Bazarof.

---

## Problemas comuns

| Mensagem / sintoma | O que fazer |
|---|---|
| "Chave inválida" ou falha ao conectar | Confira se o **ambiente** bate com a chave: chave de produção em Produção, chave de teste em Sandbox. Copie de novo, sem espaços. |
| Perdi a chave | Gere uma nova no Asaas (Parte 1) e cole de novo no Bazarof. Se quiser, apague a antiga no Asaas. |
| Webhook amarelo ("não foi configurado") | Clique em **Verificar webhook** no cartão. Se continuar, o Bazarof mostra o passo a passo manual na própria tela. |
| Conta Asaas ainda em análise | Aguarde a aprovação do Asaas; sem ela a chave de produção não funciona. |
| Quero trocar de conta Asaas | Antes de reconectar, **remova o webhook antigo** no painel da conta anterior (Integrações → Webhooks). Depois conecte a nova. |

Dúvidas? Fale com o suporte pelo próprio Bazarof.

---

<!-- Nota interna (não publicar): nomes exatos de menus do Asaas mudam com o tempo. Conferir os passos da Parte 1 numa conta real e anexar prints antes de enviar aos clientes. Campo e textos da Parte 2 conferidos em frontend/src/routes/app/settings/financeiro/+page.svelte. -->
