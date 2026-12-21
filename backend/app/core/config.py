from datetime import date
from typing import Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Bazarof"  # nome do remetente de TODOS os e-mails
    DEBUG: bool = False
    # Ambiente onde a aplicação está rodando. Aceitos: "development" | "staging"
    # | "production". Controla o fechamento do /docs, headers de segurança e
    # qualquer comportamento sensível a ambiente. Default conservador =
    # development.
    ENVIRONMENT: str = "development"

    # Trava do Celery beat: nenhuma tarefa agendada roda antes desta data
    # (00:00 de São Paulo). Vazio = sem trava. Disparos manuais do super-admin
    # (/tasks) não são afetados. Ex.: SCHEDULED_TASKS_START=2026-11-01
    SCHEDULED_TASKS_START: Optional[date] = None

    # Corte da cobrança automática: faturas com vencimento ANTERIOR a esta data
    # não viram OVERDUE, não tornam o aluno inadimplente e não recebem lembrete
    # automático (mark_overdue_invoices, send_payment_reminders e o sync com o
    # Asaas). Evita cobrar pendências antigas mal resolvidas. Vazio = sem corte.
    # Ex.: OVERDUE_BILLING_FROM=2026-11-01
    OVERDUE_BILLING_FROM: Optional[date] = None

    # Validação de e-mail nos cadastros públicos (app/core/email_validation.py):
    # consulta DNS (MX, com fallback A/AAAA) pra recusar domínio inexistente.
    # Timeout/SERVFAIL/sem rede deixam passar. Desligado na suíte de testes
    # (tests/__init__.py) — os testes do DNS mockam o resolvedor.
    EMAIL_DNS_CHECK_ENABLED: bool = True
    EMAIL_DNS_TIMEOUT_SECONDS: float = 3.0

    # URL pública do frontend (usada para montar links em e-mails)
    # Ex: "https://app.bazarof.com.br" em produção
    APP_BASE_URL: str = "http://localhost:5173"

    # Banco de dados
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/bazarof"
    # Conexão do DONO do schema, usada só no startup (create_all/ALTER). Vazio = usa DATABASE_URL.
    # Permite o app rodar com um papel sem superuser/DDL (plano RLS, fase 1).
    MIGRATION_DATABASE_URL: str = ""

    # Segurança JWT
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:3000",
    ]
    BASE_DOMAIN: str = "localhost"  # ex: "bazarof.com.br" em produção

    # Subdomínios reservados (não são tenants)
    RESERVED_SUBDOMAINS: list[str] = ["app", "api", "www", "admin", "mail", "static"]

    # Asaas — chave da PLATAFORMA (você cobra as escolas pelo SaaS)
    ASAAS_API_KEY: str = ""
    ASAAS_BASE_URL: str = "https://sandbox.asaas.com/api/v3"

    # Asaas — chave Fernet para criptografar a chave Asaas DE CADA ESCOLA no banco.
    # Independente de SECRET_KEY: rotacionar uma não invalida a outra.
    # DEPRECATED: usar ASAAS_ENCRYPTION_KEYS (plural). Mantida pra compat
    # com deploys que ainda não migraram — fallback em crypto.py.
    ASAAS_ENCRYPTION_KEY: str = ""

    # Asaas — lista de chaves Fernet (separadas por vírgula) pra rotação sem
    # downtime. Primeira = primária (usada pra criptografar novas entradas).
    # Demais = legacy (apenas decriptografam ciphertexts antigos).
    # Após rodar `rotate_asaas_keys.py` em todos os registros, remover a antiga.
    # Ex: ASAAS_ENCRYPTION_KEYS=<nova>,<antiga>
    ASAAS_ENCRYPTION_KEYS: str = ""

    # Asaas — split de receita da plataforma entre sócios.
    # ASAAS_WALLET_ID_OWNER2: wallet Asaas do sócio que recebe a parte dele automaticamente.
    # ASAAS_SPLIT_PERCENT_OWNER2: percentual (0–100) enviado ao wallet do sócio.
    # Com 50.0, cada sócio fica com 50% do valor líquido (após taxas do Asaas).
    ASAAS_WALLET_ID_OWNER2: str = ""
    ASAAS_SPLIT_PERCENT_OWNER2: float = 0.0

    # Domínio público usado para montar a URL de webhook mostrada para as escolas.
    # Ex: "https://api.bazarof.com.br". Em dev pode ficar vazio.
    PUBLIC_API_URL: str = ""

    # Artigos do site: avisa o IndexNow (Bing) ao publicar/editar. Desligar em
    # ambientes de teste pra não pingar URLs de produção.
    INDEXNOW_ENABLED: bool = True

    # Site de marketing da plataforma (blog em /blog, servido pelo SvelteKit).
    # Usado nas URLs públicas dos artigos da plataforma e no ping do IndexNow.
    PLATFORM_SITE_URL: str = "https://bazarof.com.br"

    # Token para autenticar o webhook Asaas de cobranças da plataforma (escola → plataforma).
    # Gere com: python -c "import secrets; print(secrets.token_urlsafe(32))"
    ASAAS_PLATFORM_WEBHOOK_TOKEN: str = ""

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"

    # Resend (e-mail transacional)
    RESEND_API_KEY: str = ""
    RESEND_FROM_ADDRESS: str = "noreply@bazarof.com.br"

    # Recebimento de e-mail (@bazarof.com.br → Resend Receiving → webhook → Gmail).
    # Chave SEPARADA da de envio: ler e-mail recebido exige "Full access" no Resend,
    # e a RESEND_API_KEY continua restrita a envio. Qualquer um vazio = desligado.
    RESEND_INBOUND_API_KEY: str = ""
    RESEND_INBOUND_WEBHOOK_SECRET: str = ""  # whsec_... (painel Resend → Webhooks)
    INBOUND_FORWARD_TO: str = ""             # ex.: contato.bazarof@gmail.com

    # Suporte interno — destino dos tickets abertos via /app/support
    # Vazio = grava no banco mas não envia email (logado como warning).
    SUPPORT_EMAIL: str = ""

    # Alerta de erro 500 (só em ENVIRONMENT=production). Vazio = desligado.
    # Leva só código/rota/exceção — nunca mensagem da exceção nem dados do usuário.
    ERROR_ALERT_EMAIL: str = "bazaroftech@gmail.com"
    # No máximo 1 e-mail por (método + rota) nesta janela.
    ERROR_ALERT_THROTTLE_SECONDS: int = 3600

    # SMTP (Gmail com App Password, ou qualquer SMTP autenticado)
    EMAIL_HOST: str = ""
    EMAIL_PORT: int = 587
    EMAIL_USER: str = ""
    EMAIL_PASSWORD: str = ""

    @field_validator("EMAIL_HOST", "EMAIL_USER", mode="before")
    @classmethod
    def _strip_str(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v

    # WAHA (WhatsApp HTTP API — auto-hospedado)
    WAHA_BASE_URL: str = ""       # ex: "http://localhost:3000"
    WAHA_API_KEY: str = ""
    WAHA_SESSION: str = "default"

    # Anthropic (IA para feedbacks pós-aula — Módulo 11)
    ANTHROPIC_API_KEY: str = ""
    AI_MODEL: str = "claude-haiku-4-5-20251001"   # Haiku: rápido e econômico para geração de texto

    # NVIDIA NIM (IA para análises de risco e retenção)
    NVIDIA_API_KEY: str = ""
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    NVIDIA_MODEL: str = "moonshotai/kimi-k2.6"

    # Google Places API (importação de avaliações do Google Meu Negócio)
    GOOGLE_PLACES_API_KEY: str = ""

    # DocuSeal (assinatura digital de contratos)
    DOCUSEAL_API_KEY: str = ""
    DOCUSEAL_BASE_URL: str = "https://api.docuseal.com"
    DOCUSEAL_WEBHOOK_SECRET: str = ""
    ASAAS_WEBHOOK_SECRET: str = ""  # token gerado no painel Asaas (campo "Token de autenticação")
    # ID do template base criado no painel DocuSeal (usado como base para clone por contrato)
    DOCUSEAL_TEMPLATE_ID: int = 0
    # Caminho do volume docuseal_data montado no backend (Community Edition)
    DOCUSEAL_DATA_DIR: str = "/docuseal_data"
    # URL pública do DocuSeal (acessível pelo browser do usuário)
    # Ex.: http://localhost:3090 em dev, https://docuseal.meudominio.com em prod
    DOCUSEAL_PUBLIC_URL: str = ""

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
