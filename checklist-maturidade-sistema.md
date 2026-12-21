# Checklist de Maturidade Técnica — Questionário de Sistema

> Use este documento como **auditoria por sistema**. Cada pilar tem perguntas objetivas.
> Regra: resposta sem **evidência** (link, arquivo, print, commit) conta como `NÃO`.

**Sistema avaliado:** `____________________`
**Responsável técnico:** `____________________`
**Data da avaliação:** `____ / ____ / ______`
**Ambiente:** ( ) Produção ( ) Homologação ( ) Ambos

---

## Placar Geral

| # | Pilar | Status | Evidência | Risco se ausente |
|---|-------|--------|-----------|------------------|
| 1 | PRD — Documento do que o sistema faz | ⬜ | | Construir a coisa errada |
| 2 | UML — Mapa do sistema | ⬜ | | Sistema funciona "por milagre" |
| 3 | RBAC — Tabela de quem pode o quê | ⬜ | | Acesso indevido |
| 4 | Multi-tenancy — Separação de clientes | ⬜ | | Vazamento entre clientes |
| 5 | RLS — Trava dentro do banco | ⬜ | | Bypass pela interface/API |
| 6 | Secrets — Nenhuma senha no código | ⬜ | | Credencial exposta no repositório |
| 7 | Arquitetura modular — Catálogo + feature flags | ⬜ | | Frankenstein de funcionalidades |
| 8 | Error reporting — Botão de reportar erro | ⬜ | | Chamado sem contexto, retrabalho |
| 9 | Testes automáticos | ⬜ | | Cliente acha o bug antes de você |
| 10 | Security audit — Gate de deploy | ⬜ | | Vulnerabilidade em produção |
| 11 | WAF + Bot Fight + Rate Limiting | ⬜ | | Tráfego malicioso direto no servidor |
| 12 | TLS/SSL + HSTS | ⬜ | | Tráfego interceptável |

**Legenda:** ✅ Completo · 🟡 Parcial · ❌ Ausente · ➖ Não aplicável (justificar)

---

## 1. Documento do que o sistema faz
**PRD — Product Requirements Document**

Antes de abrir o editor de código, o time escreve o que o sistema precisa entregar. É o papel que impede a equipe de descobrir no fim que construiu a coisa errada.

**Perguntas:**
1. Existe um PRD escrito e versionado para este sistema? Onde está?
2. O PRD define o problema, o usuário-alvo e o critério de sucesso — ou só lista telas?
3. Quem aprovou o PRD antes do início do desenvolvimento?
4. Quando o PRD foi atualizado pela última vez? Ele reflete o sistema que está em produção hoje?
5. Existe processo definido para mudança de escopo (quem pede, quem aprova, onde registra)?
6. O que está **explicitamente fora** do escopo está documentado?

**Evidência esperada:** link do documento, histórico de versões, registro de aprovação.

---

## 2. Mapa do sistema
**UML — diagrama de classes e sequência**

É o desenho de quem conversa com quem dentro do sistema. Qual classe chama qual, por onde o dado passa, o que acontece quando o usuário clica naquele botão.

**Perguntas:**
1. Existe diagrama de arquitetura/componentes atualizado?
2. Existe diagrama de sequência para os 3 fluxos mais críticos? Quais são esses fluxos?
3. O modelo de dados (ER) está documentado?
4. As integrações externas estão mapeadas (quem chama quem, autenticação, timeout, fallback)?
5. Um desenvolvedor novo consegue entender o fluxo principal só com a documentação, sem ler o código?
6. O diagrama é atualizado como parte do processo de mudança ou só quando alguém lembra?

**Evidência esperada:** arquivos de diagrama (Mermaid, draw.io, PlantUML) no repositório.

---

## 3. Tabela de quem pode o quê
**RBAC — matriz de níveis de acesso**

Dono vê tudo. Admin vê quase tudo. Gerente vê o que é dele. Cliente vê só o próprio cadastro. Cada função ganha uma linha na tabela com as permissões exatas. Se tem célula em branco, alguém vai acessar o que não deveria.

**Perguntas:**
1. Existe uma matriz de permissões documentada (papel × recurso × ação)?
2. Todos os papéis do sistema estão listados? Existe alguma célula em branco na matriz?
3. A autorização é validada no **backend** ou só escondendo botão no frontend?
4. Existe teste automatizado que valida que o papel X não acessa o recurso Y?
5. Como é feita a concessão e a revogação de acesso? Existe registro (log de auditoria)?
6. Existe conta com privilégio máximo compartilhada entre pessoas?
7. Quando alguém sai da empresa/cliente, qual o processo e o prazo de revogação?

**Matriz (preencher):**

| Papel | Recurso/Módulo | Ver | Criar | Editar | Excluir | Exportar |
|-------|----------------|-----|-------|--------|---------|----------|
| Dono | | | | | | |
| Admin | | | | | | |
| Gerente | | | | | | |
| Operador | | | | | | |
| Cliente | | | | | | |

---

## 4. Separação de clientes
**Multi-tenancy — isolamento por tenant_id**

Se o sistema atende mais de uma empresa, cada uma vive num compartimento separado. O `tenant_id` é a chave que garante que o cliente A nunca trombe com dado do cliente B.

**Perguntas:**
1. O sistema é multi-tenant? Qual a estratégia: banco separado, schema separado ou `tenant_id` na linha?
2. **Todas** as tabelas com dado de cliente possuem a coluna de isolamento? Existe exceção?
3. O filtro de tenant é aplicado automaticamente (middleware/ORM) ou depende do desenvolvedor lembrar em cada query?
4. O `tenant_id` vem do token/sessão do servidor ou pode ser enviado pelo cliente na requisição?
5. Existe teste automatizado que tenta acessar dado de outro tenant e espera falha?
6. Uploads, arquivos, cache, filas e logs também são isolados por tenant — ou só o banco?
7. Relatórios e exportações respeitam o isolamento?
8. Já houve incidente de vazamento entre tenants? O que foi feito?

---

## 5. Trava dentro do banco
**RLS — Row Level Security**

A trava de acesso mora no banco de dados. Mesmo que alguém descubra como burlar a interface, o banco se recusa a entregar linhas que não pertencem àquele usuário.

**Perguntas:**
1. Existe controle de acesso na camada de banco (RLS, views restritas, ou usuários com escopo limitado)?
2. Se sim, quais tabelas estão cobertas e quais ficaram de fora?
3. A aplicação conecta no banco com usuário de baixo privilégio ou com superusuário/root?
4. Se a aplicação for comprometida, o banco ainda protege alguma coisa? O que exatamente?
5. Existe teste que conecta direto no banco com credencial de aplicação e tenta ler dado de outro cliente?
6. Backups e réplicas de leitura mantêm as mesmas restrições?

> **Nota:** RLS nativo existe em PostgreSQL, SQL Server e Oracle. Em MySQL/MariaDB não há RLS nativo — nesse caso, documentar o mecanismo equivalente (usuário restrito + views + filtro obrigatório em camada de dados) e como ele é garantido.

---

## 6. Nenhuma senha no código
**Secrets management — variáveis de ambiente (.env)**

Regra: chave de API, senha do banco ou token **nunca** podem ficar no código-fonte.

**Perguntas:**
1. Existe alguma credencial hardcoded no código hoje? (rodar varredura, não responder de memória)
2. O `.env` está no `.gitignore`? Existe um `.env.example` sem valores reais?
3. Já houve credencial commitada no histórico do Git? Ela foi **rotacionada** ou só removida do arquivo?
4. Onde ficam os secrets de produção (cofre, variáveis de ambiente do provedor, arquivo no servidor)?
5. Quem tem acesso aos secrets de produção? Existe lista?
6. Existe política de rotação de chaves? Qual a periodicidade?
7. Existe varredura automática de secrets no pipeline (pre-commit hook ou CI)?
8. Secrets aparecem em logs, mensagens de erro ou URLs?

**Comando de verificação sugerido:**
```bash
git log -p | grep -iE "(password|senha|api[_-]?key|secret|token)\s*=\s*['\"]"
```

---

## 7. Catálogo de funcionalidades
**Arquitetura modular — catálogo de apps + feature flags**

Cada pedaço do sistema é um módulo independente que liga e desliga. O cliente ativa só o que faz sentido para ele. Isso evita aquele Frankenstein de 40 funcionalidades empilhadas que ninguém pediu, ninguém usa, e o time fica pagando manutenção em tudo.

**Perguntas:**
1. Existe um catálogo escrito dos módulos/funcionalidades do sistema?
2. É possível ligar e desligar um módulo por cliente sem alterar código e sem novo deploy?
3. Existe mecanismo de feature flag? Onde as flags ficam armazenadas?
4. Existe processo de limpeza de flags antigas (flag que virou permanente e nunca foi removida)?
5. Quantas funcionalidades existem hoje e quantas têm uso medido? Existe telemetria de uso?
6. Qual funcionalidade poderia ser desligada hoje sem ninguém reclamar? Como você sabe?
7. Um módulo quebrado derruba o sistema inteiro ou degrada só a própria área?

---

## 8. Botão de reportar erro
**Error reporting — error boundary + captura de logs**

Em toda tela, visível, sem esconder em menu. O botão tira print da tela automaticamente, captura o log do erro e joga numa fila. Quando algo quebra, o cliente não vai abrir chamado com detalhe técnico. Ele manda "deu erro" e a equipe passa 40 minutos tentando reproduzir o que nem sabe qual foi.

**Perguntas:**
1. Existe botão de reportar erro visível em todas as telas?
2. O report captura automaticamente: URL, usuário, tenant, timestamp, stack trace, print da tela e versão do build?
3. Existe error boundary que evita tela branca quando um componente quebra?
4. Para onde vão os reports? Alguém é notificado ou eles se acumulam numa fila?
5. Qual o tempo médio entre o erro acontecer e o time ficar sabendo?
6. Existe monitoramento de erro no backend (Sentry, log centralizado, APM)?
7. O usuário recebe retorno de que o report foi recebido?
8. Os logs guardam dado sensível? Existe mascaramento?

---

## 9. Testes automáticos
**Testes unitários, de integração e E2E**

Tem robô rodando o sistema inteiro a cada alteração no código. Ele testa função por função, a comunicação entre elas, e o fluxo completo do usuário. Se algo quebrou, o robô grita antes do cliente perceber.

**Perguntas:**
1. Existem testes automatizados? Quantos e de quais tipos (unitário / integração / E2E)?
2. Qual a cobertura atual? Quais áreas críticas estão **sem** cobertura?
3. Os testes rodam automaticamente a cada push/PR ou só quando alguém lembra de rodar?
4. Teste quebrado **bloqueia** o merge/deploy ou é possível ignorar?
5. Existem testes E2E dos fluxos que geram dinheiro (login, cadastro, pagamento, emissão)?
6. Existem testes específicos de segurança (isolamento de tenant, permissão por papel)?
7. Quanto tempo leva a suíte completa? Alguém desativou teste por estar lento ou instável?
8. Existe ambiente de homologação com dado representativo?

---

## 10. Auditoria de segurança
**Security audit — gate de deploy**

Antes de publicar, alguém da equipe passa um pente-fino procurando vulnerabilidade. Dependência desatualizada, rota exposta, permissão frouxa. Se a auditoria reprovar, o deploy trava.

**Perguntas:**
1. Existe checklist de segurança obrigatório antes do deploy? Quem executa?
2. A reprovação **trava** o deploy tecnicamente ou é só recomendação?
3. Existe varredura automática de dependências vulneráveis (`npm audit`, `pip-audit`, Dependabot)?
4. Quantas vulnerabilidades conhecidas estão abertas hoje? Quantas são críticas?
5. Existe rota de API sem autenticação? A lista foi revisada?
6. Endpoints de debug, docs interativos (`/docs`) e painéis administrativos estão expostos em produção?
7. Quando foi a última revisão de segurança? Por quem?
8. Existe teste de intrusão (interno ou externo) já realizado?

---

## 11. Escudo na frente do site
**WAF + Bot Fight Mode + Rate Limiting**

Firewall de aplicação, bloqueio de bots maliciosos e limite de requisições por IP. É o filtro que barra tráfego suspeito antes de bater no servidor. Sem isso, o sistema recebe visita de robô o dia inteiro, e uma hora alguém acha a porta aberta.

**Perguntas:**
1. Existe WAF na frente da aplicação? Qual provedor e quais regras estão ativas?
2. Existe rate limiting? Qual o limite, por qual chave (IP, usuário, token) e em quais rotas?
3. Rotas sensíveis (login, recuperação de senha, envio de OTP, exportação) têm limite mais restrito?
4. Existe proteção contra bot / scraping automatizado?
5. O IP real do servidor está exposto (permitindo contornar o WAF)?
6. Existe proteção contra DDoS? O que acontece hoje num pico anormal de tráfego?
7. Existe alerta quando o volume de bloqueios sobe de forma anômala?
8. Alguém revisa os logs de bloqueio periodicamente?

---

## 12. HTTPS e cadeado verde
**TLS/SSL + HSTS — Full (Strict)**

Criptografia de ponta a ponta entre o navegador e o servidor.

**Perguntas:**
1. Todo o tráfego é HTTPS? Existe alguma rota, subdomínio ou asset ainda em HTTP?
2. HTTP redireciona automaticamente para HTTPS?
3. HSTS está habilitado? Qual o `max-age`? Inclui subdomínios?
4. O modo do proxy/CDN é **Full (Strict)** ou apenas Flexible/Full? (Flexible deixa o trecho CDN→servidor sem criptografia)
5. Qual a data de expiração do certificado? A renovação é automática? Existe alerta?
6. Existe conteúdo misto (mixed content) em alguma tela?
7. Qual a nota atual no SSL Labs?
8. A comunicação **interna** entre serviços (app ↔ banco, app ↔ API) também é criptografada?

---

## Fechamento da Auditoria

**Pontuação:** `____ / 12` pilares completos

### Top 3 riscos identificados

| # | Risco | Pilar | Impacto se explorado | Prazo de correção | Responsável |
|---|-------|-------|----------------------|-------------------|-------------|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |

### Itens não aplicáveis (com justificativa)

| Pilar | Justificativa | Aprovado por |
|-------|---------------|--------------|
| | | |

**Próxima reavaliação:** `____ / ____ / ______`
