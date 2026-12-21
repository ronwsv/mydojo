# Mapa do Sistema — Bazarof

> Evidência do **Pilar 2 (UML)** do [checklist de maturidade](checklist-maturidade-bazarof.md).
> Levantado em 26/10/2026 a partir do código, do `docker-compose.yml`, do Caddyfile do sistema e do
> grafo do graphify (`graphify-out/`: 5313 nós, 13880 arestas, 232 comunidades).
> **Atualize este arquivo quando mudar fluxo, integração ou tabela.** Para regenerar o grafo:
> `sudo -u ubuntu -H scripts/graphify-svelte update .` (sem LLM, ~20s).

---

## 1. Componentes

```mermaid
flowchart LR
  subgraph Clientes
    B[Staff da escola<br/>bazarof.com.br/app]
    P[Portal do aluno]
    S[Site público da escola<br/>+ /artigos E2L]
    EXT[Webhooks<br/>Asaas / DocuSeal]
  end

  C{{Caddy do sistema<br/>systemd, TLS}}
  B --> C
  P --> C
  S --> C
  EXT --> C

  subgraph Docker[docker-compose bizcore]
    FE[bizcore_frontend<br/>SvelteKit :5174]
    API[bizcore_backend<br/>FastAPI :8020<br/>api.bazarof.com.br]
    W[bizcore_worker<br/>Celery worker<br/>SEM beat]
    DB[(bizcore_db<br/>Postgres)]
    R[(bizcore_redis<br/>broker + blacklist JWT)]
    DS[bizcore_docuseal<br/>docuseal.bazarof.com.br]
    WA[bizcore_waha<br/>WhatsApp — desligado]
    UM[bizcore_umami<br/>analytics.bazarof.com.br]
    E2L[e2l_site nginx]
  end

  C -->|bazarof.com.br| FE
  C -->|api.bazarof.com.br| API
  C -->|docuseal.*| DS
  C -->|/stats, analytics.*| UM
  C -->|enjoy2learn-idiomas.com.br| E2L

  FE -->|fetch + X-Tenant-Subdomain| API
  API --> DB
  API --> R
  W --> DB
  W --> R
  API -->|REST + SQLite compartilhado| DS
  API -.->|X-Api-Key| WA

  API --> ASA[(Asaas<br/>PIX/boleto)]
  W --> ASA
  API --> RES[(Resend<br/>e-mail)]
  API --> NV[(NVIDIA NIM<br/>Kimi K2)]
  API -.-> ANT[(Anthropic<br/>chave vazia = mock)]
```

- **Tenant** é resolvido pelo subdomínio do `Host`; para hosts reservados (`app`, `api`…) vale o header `X-Tenant-Subdomain` (`backend/app/core/middleware.py`). No domínio da E2L o Caddy força `e2l`.
- **Redis**: broker do Celery + cache da blacklist de JWT (fonte de verdade no Postgres).
- ⚠️ **Celery beat não roda**: `celery_app.py` define 10 jobs agendados, mas o compose só sobe `celery worker` (sem `-B`, sem serviço `beat`). Ver seção 5.

---

## 2. Fluxos críticos (sequência)

### 2a. Cobrança — mensalidade → Asaas → webhook → paga

```mermaid
sequenceDiagram
  autonumber
  participant Beat as Celery beat (NÃO roda hoje)
  participant FS as financial_service.py
  participant AC as AsaasClient (payment_gateway.py)
  participant AS as Asaas
  participant API as endpoints/financial.py
  participant DB as Postgres
  participant NS as notification_service

  Beat->>DB: generate_monthly_invoices() → Invoice PENDING
  Note over Beat,FS: na prática hoje: POST /financial/send-pending (manual)
  FS->>AC: create_customer() se aluno sem asaas_customer_id (exige CPF)
  AC->>AS: POST /customers (15s)
  FS->>AC: create_payment() → POST /payments (15s)
  FS->>AC: get_pix_qrcode() 3 tentativas
  FS->>DB: asaas_payment_id, url, PIX
  AS-->>API: POST /financial/webhooks/asaas/{token} + asaas-access-token
  API->>DB: Tenant pelo token; Invoice por asaas_payment_id + tenant_id
  API->>FS: resolve_webhook_status()
  alt apply
    API->>FS: apply_webhook_payment(): PAID, DEFAULTER→ACTIVE
    API->>NS: send_payment_confirmation_email() (síncrono)
  else idempotente / inválido
    API->>DB: WebhookLog(outcome), 200
  end
```

- Baixa **manual** é outro caminho: `POST /financial/{id}/mark-paid` → `mark_invoice_paid()`.
- Máquina de estados bloqueia `PAID→OVERDUE` e `CANCELLED→PAID`; payload salvo em `WebhookLog` com PII mascarada.
- O fallback `sync_pending_invoices_with_asaas` (a cada 30 min) e a marcação de vencidas dependem do beat → hoje **não executam**.

### 2b. Contrato — rascunho → PDF → DocuSeal → assinado

```mermaid
sequenceDiagram
  autonumber
  actor Esc as Escola (OWNER/ADMIN)
  participant API as endpoints/contracts.py
  participant PDF as contract_pdf.py
  participant DSv as services/docuseal.py
  participant DS as DocuSeal
  participant NS as notification_service
  actor Al as Aluno
  participant DB as Postgres

  Esc->>API: POST /contracts/
  API->>DB: Contract DRAFT (snapshot do aluno)
  API->>PDF: generate_contract_pdf() → PDF + sidecar {id}.json
  Esc->>API: POST /contracts/{id}/send
  API->>DB: SELECT … FOR UPDATE
  API->>DSv: create_submission()
  DSv->>DS: clona template (30s)
  DSv->>DS: troca o PDF escrevendo DIRETO no SQLite/storage
  DSv->>DS: POST /api/submissions send_email=false (60s)
  API->>DB: status SENT
  API->>NS: e-mail com link (+ WhatsApp só se WAHA disponível)
  Al->>DS: assina + CPF
  DS-->>API: POST /contracts/webhook/docuseal (X-Docuseal-Secret)
  API->>DSv: confere e-mail do signatário = aluno
  API->>DB: ACTIVE, signed_at
  API->>DSv: store_signed_documents() (best-effort; backfill por script)
```

### 2c. Acesso — login staff, MFA, refresh, tenant

```mermaid
sequenceDiagram
  autonumber
  actor U as Staff
  participant FE as client.ts
  participant MW as TenantMiddleware
  participant A as endpoints/auth.py
  participant D as deps.get_current_user
  participant BL as token_blacklist (Redis→Postgres)

  U->>FE: e-mail + senha
  FE->>A: POST /auth/login (5/min)
  A->>A: senha, is_verified, tenant ativo
  alt totp_enabled
    A-->>FE: 401 mfa_required
    FE->>A: login + TOTP ou backup code
  end
  A-->>FE: access (memória) + refresh (localStorage)
  FE->>MW: GET /api/v1/… Bearer + X-Tenant-Subdomain
  MW->>MW: Tenant ativo, TRIAL/ACTIVE (402 se trial venceu)
  MW->>D: request.state.tenant
  D->>BL: is_revoked(jti)
  D->>D: tenant do usuário == tenant da requisição
  FE->>A: POST /auth/refresh no 401 (rotaciona e revoga o antigo)
```

- Super-admin, contador da plataforma e aluno têm logins próprios (`superadmin_access`, `accountant_platform_access`, `student_access`).
- Se Redis **e** Postgres caírem, `is_revoked` libera (fail-open, decisão documentada no código).

---

## 3. Modelo de dados (ER — entidades centrais)

```mermaid
erDiagram
  TENANT ||--o{ USER : "tenant_id (NULL p/ SUPERADMIN)"
  TENANT ||--o{ STUDENT : tenant_id
  TENANT ||--o{ LEAD : tenant_id
  TENANT ||--o{ CONTRACT_MODALITY : tenant_id
  TENANT ||--o| SITE_CONTENT : "1:1"
  TENANT ||--o{ SITE_POST : tenant_id
  TENANT ||--o{ NOTIFICATION_LOG : tenant_id
  TENANT ||--o{ EXPENSE : tenant_id
  TENANT ||--o{ PLATFORM_PAYMENT : "assinatura da escola"
  TENANT ||--o{ ACCOUNTANT_TENANT_ACCESS : tenant_id
  PLATFORM_ACCOUNTANT ||--o{ ACCOUNTANT_TENANT_ACCESS : accountant_id
  TENANT ||--o{ SUPPORT_TICKET : "tenant_id (opcional)"
  USER ||--o{ LESSON : teacher_id
  USER ||--o{ CONTRACT : created_by
  STUDENT ||--o{ LESSON : student_id
  STUDENT ||--o{ CONTRACT : student_id
  STUDENT ||--o{ INVOICE : student_id
  STUDENT ||--o{ CERTIFICATE : student_id
  STUDENT ||--o{ STUDENT_NOTE : student_id
  CONTACT_MESSAGE ||--o| LEAD : contact_message_id
  LEAD |o--o| STUDENT : converted_student_id
  INVOICE ||--o{ WEBHOOK_LOG : invoice_id
```

- Não existe tabela de assinatura: plano/status/trial ficam no `Tenant`; cobranças da plataforma em `PlatformPayment`.
- `NotificationLog` usa referência polimórfica (`ref_type` + `ref_id`, sem FK).
- Isolamento depende de `tenant_id` filtrado à mão (~251 pontos); **não há RLS**.

---

## 4. Integrações externas

| Integração | Quem chama | Autenticação | Timeout | Retry / fallback | Webhook de volta |
|---|---|---|---|---|---|
| Asaas (alunos) | `services/payment_gateway.py`, `financial_service.py`, `worker/tasks.py` | API key **por escola**, cifrada no banco | 10s / 15s | PIX 3x; sync a cada 30 min **(depende do beat — parado)** | `POST /financial/webhooks/asaas/{token}` |
| Asaas (plataforma) | `platform_billing.py`, `tasks.generate_platform_invoices` | API key da plataforma + split | 10s / 15s | idem | `/subscription/webhooks/platform/{token}`, `/admin/webhooks/asaas` |
| DocuSeal | `services/docuseal.py` | `X-Auth-Token` + **escrita direta no SQLite** do volume | 15–60s | sem retry; falha → 502 e contrato segue DRAFT | `POST /contracts/webhook/docuseal` (segredo, `compare_digest`) |
| Resend (e-mail) | `services/notifications.py` | Bearer | 10s (30s c/ anexo) | 3x em erro transitório | — |
| WAHA (WhatsApp) | `services/waha.py` | `X-Api-Key` | 15s | **desligado de propósito**; telas escondem via `is_available()` | — |
| NVIDIA NIM (Kimi K2) | `nvidia_ai_service.py`, `contract_import_ai.py` | Bearer | 120s | sem retry; UI mostra "indisponível" | — |
| Anthropic (Haiku) | `services/ai_feedback.py` | API key (SDK) | padrão SDK | **chave vazia em produção → devolve texto simulado** | — |
| Umami | `routes/+layout.svelte` | — | — | fire-and-forget; desligado em `/app` e `/admin` | — |
| IndexNow / Google Places | `site_blog.py`, `site_content.py` | chave | 10s | sem retry | — |

---

## 5. O que o grafo revela (hubs e riscos)

**God nodes** (`graphify god-nodes`): `Student` 142 · `Tenant` 142 · `UserRole` 119 · `User` 84 · `NotificationTemplate` 68 · `StudentStatus` 67 · `Lesson` 61 · `today_sp()` 52. Sem ciclos de import.

1. **Celery beat ausente** — os 10 jobs agendados (mensalidades do dia 1, vencidas, sync Asaas, retry de cancelamento, renovação, limpeza de logs) não executam. Em 26/10: 0 faturas `OVERDUE` e 38 `PENDING` já vencidas.
2. **Tenant e papel como convenção** — `Tenant`/`Student`/`UserRole` tocam quase tudo; isolamento e autorização são `where`/`require_role` espalhados, sem rede de segurança no banco.
3. **Arquivos monolíticos** — `worker/tasks.py` (1445 linhas, coesão 0.05), `contract_pdf.py` (1317), `schedule_service.py` (1279), `notification_service.py` (1061), `auth.py` (1042); no front `app/schedule/+page.svelte` (1785).
4. **Acoplamento ao interior do DocuSeal** — upgrade da imagem pode quebrar o envio de contratos em silêncio; fixar versão + teste de fumaça.
5. **Bloqueio do event loop** — rotas `async` (webhook Asaas, `TenantMiddleware`) fazem I/O síncrono (httpx com `time.sleep`, sessão Postgres).
