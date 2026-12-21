# Plano de Evolução de Capacidade e Estrutura

## Objetivo

Preparar o sistema para suportar mais usuários simultâneos com estabilidade, usando a versão local como base de trabalho antes de qualquer mudança grande de infraestrutura.

O foco aqui não é trocar a stack inteira. O foco é reduzir gargalos reais do backend atual, melhorar concorrência, evitar picos de memória e deixar o projeto pronto para crescer sem virar um conjunto difícil de operar.

## Situação Atual

Hoje o sistema roda com uma arquitetura simples e funcional:

- Backend FastAPI com um único processo Uvicorn.
- PostgreSQL e Redis no mesmo host.
- Celery separado para tarefas assíncronas.
- Frontend e serviços auxiliares também no mesmo servidor.
- Muitas rotas usam ORM síncrono e consultas diretas ao banco.

Na prática, isso significa que a capacidade não está limitada por espaço em disco, e sim por:

- concorrência do backend;
- latência das consultas;
- jobs pesados executando junto com o tráfego web;
- integrações externas que bloqueiam resposta;
- memória compartilhada entre vários serviços no mesmo servidor.

## Direção Estratégica

A sequência correta é:

1. Medir o comportamento atual.
2. Reduzir gargalos de aplicação e banco.
3. Separar melhor tráfego web de processamento assíncrono.
4. Só depois pensar em middleware de eventos ou streaming.

AutoMQ entra apenas na última etapa, se o produto realmente passar a precisar de arquitetura orientada a eventos em escala. Para o estágio atual, não é a primeira alavanca de ganho.

## Plano Por Fases

### Fase 1: Baseline e visibilidade

Meta: entender onde o sistema realmente perde capacidade.

Tarefas:

- medir latência média e p95 dos endpoints mais usados;
- medir CPU e memória por container em uso normal e sob carga;
- identificar rotas mais lentas do dashboard, financeiro, contratos e alunos;
- registrar tempo de resposta em login, listagem, criação e relatórios;
- separar métricas de tráfego web e tarefas Celery.

Entregáveis:

- checklist de métricas atuais;
- lista dos 10 endpoints mais custosos;
- nota de capacidade inicial para o servidor atual.

Critério de saída:

- saber quais rotas limitam a escala antes de mexer na arquitetura.

### Fase 2: Ganhos rápidos no backend

Meta: aumentar concorrência sem refatoração grande.

Tarefas:

- revisar o modelo de execução do backend;
- considerar mais de um worker Uvicorn/Gunicorn, respeitando a RAM disponível;
- ajustar pool de conexão do PostgreSQL;
- revisar sessões e fechamento de conexão;
- reduzir queries repetidas e leituras desnecessárias;
- garantir paginação em listagens grandes;
- revisar endpoints que fazem trabalho pesado de forma síncrona.

Entregáveis:

- backend com execução mais paralela;
- banco com conexão mais previsível;
- menos consultas por requisição;
- menor risco de timeout em picos.

Critério de saída:

- o sistema aguenta mais requisições ao mesmo tempo sem aumento brusco de erro ou latência.

### Fase 3: Separação de responsabilidades

Meta: tirar trabalho lento do caminho do usuário.

Tarefas:

- mover o que for possível para Celery;
- evitar que relatórios grandes travem request web;
- reavaliar notificações em lote;
- revisar integração com Asaas, DocuSeal, WhatsApp e IA;
- padronizar timeouts e retries;
- evitar chamadas externas dentro de fluxos críticos quando houver alternativa assíncrona.

Entregáveis:

- rotas web mais leves;
- processamento demorado assíncrono;
- menos variação de tempo de resposta.

Critério de saída:

- o usuário percebe o sistema mais responsivo mesmo quando há jobs pesados rodando.

### Fase 4: Escala operacional do servidor

Meta: preparar o host para crescer sem quebrar o que já funciona.

Tarefas:

- separar serviços críticos se necessário;
- definir limites de memória por container;
- observar consumo real de Postgres, Redis, backend e worker;
- avaliar se frontend e serviços auxiliares podem sair do mesmo host;
- criar rotina de reinício e health check consistente;
- revisar logs, backups e recuperação.

Entregáveis:

- topologia mais previsível;
- menos disputa por memória;
- maior disponibilidade.

Critério de saída:

- o servidor aguenta crescimento sem entrar em comportamento instável.

### Fase 5: Expansão arquitetural

Meta: preparar o produto para múltiplos nós ou serviços especializados.

Tarefas:

- separar API, worker e banco em papéis mais claros;
- avaliar cache de leitura para endpoints quentes;
- revisar se vale adicionar fila dedicada para eventos de negócio;
- só nessa fase avaliar AutoMQ ou Kafka-like para eventos internos;
- modelar eventos de domínio se houver múltiplos consumidores reais.

Entregáveis:

- arquitetura pronta para horizontalizar;
- backlog claro para event streaming, se necessário.

Critério de saída:

- o sistema já não depende de um único servidor para continuar crescendo.

## Onde AutoMQ Pode Entrar

AutoMQ só faz sentido se o projeto evoluir para um cenário com estas características:

- muitos eventos internos independentes;
- replay de eventos como requisito;
- múltiplos consumidores por evento;
- necessidade de desacoplar módulos grandes;
- processamento em streaming com alta taxa e retenção de eventos.

Se o uso principal continuar sendo CRUD, cobrança, agenda, contratos e notificações, o melhor investimento costuma ser backend, banco, cache e filas assíncronas tradicionais.

## Prioridades Práticas

### Prioridade 1

- medir baseline real;
- entender endpoints mais caros;
- mapear picos de uso.

### Prioridade 2

- melhorar concorrência do backend;
- ajustar pool de banco;
- reduzir queries e payloads grandes.

### Prioridade 3

- separar tarefas pesadas em Celery;
- estabilizar integrações externas;
- proteger rotas críticas.

### Prioridade 4

- rever topologia do servidor;
- isolar serviços com mais consumo;
- preparar observabilidade mínima.

### Prioridade 5

- avaliar barramento de eventos, fila dedicada ou AutoMQ somente se houver demanda real.

## Critérios De Aceite

O plano pode ser considerado bem encaminhado quando:

- o backend responde com estabilidade sob carga moderada;
- o consumo de memória fica previsível;
- tarefas em lote não derrubam a experiência do usuário;
- consultas lentas foram reduzidas;
- existe base clara para decidir se a próxima etapa será escala vertical, horizontal ou por eventos.

## Próximos Passos Recomendados

1. Rodar uma medição simples do ambiente atual com foco em CPU, RAM e tempo de resposta.
2. Listar as 10 rotas mais críticas e revisar uma por uma.
3. Definir um alvo inicial de workers do backend compatível com 4 GB de RAM.
4. Separar o que pode ir para Celery e o que deve ficar síncrono.
5. Revisar se algum caso de uso já justifica AutoMQ ou se isso pode ficar para uma segunda etapa.
