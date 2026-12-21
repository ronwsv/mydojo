import ipaddress
from datetime import datetime

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from sqlmodel import Session, select

from app.core.config import settings


def _is_ip_host(host: str) -> bool:
    """True se o host é IPv4/IPv6 (ex: 187.127.251.125, ::1)."""
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


# Rotas que a escola com assinatura bloqueada ainda pode usar. Também usadas
# por deps.get_current_user (o bloqueio de verdade, baseado no token).
_BLOCKED_ALLOWED_EXACT = {"/api/v1/tenants/me"}           # GET + PATCH (CPF/CNPJ)
_BLOCKED_ALLOWED_PREFIXES = (
    "/api/v1/auth/",          # login, /auth/me, MFA, logout
    "/api/v1/subscription/",  # planos + upgrade (pagar)
    "/api/v1/users/me",       # perfil
    "/api/v1/support/",       # falar com o suporte
)


def blocked_path_allowed(path: str) -> bool:
    return path in _BLOCKED_ALLOWED_EXACT or path.startswith(_BLOCKED_ALLOWED_PREFIXES)


def subscription_blocked(tenant) -> bool:
    """True quando a escola precisa assinar para continuar: INACTIVE ou TRIAL vencido.

    Escolas isentas (billing_exempt) nunca são bloqueadas.
    """
    from app.models.tenant import SubscriptionStatus

    if tenant is None or tenant.billing_exempt:
        return False
    if tenant.subscription_status == SubscriptionStatus.INACTIVE:
        return True
    return (
        tenant.subscription_status == SubscriptionStatus.TRIAL
        and tenant.trial_ends_at is not None
        and tenant.trial_ends_at < datetime.utcnow()
    )


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Extrai o subdomínio do header Host e injeta o tenant em request.state.tenant.

    Exemplos:
      - app.bazarof.com.br  → subdomínio reservado, passa sem tenant
      - maria.bazarof.com.br → busca tenant com subdomain="maria"
      - localhost:8000      → sem subdomínio, passa sem tenant (dev)
      - 187.127.251.125     → IP literal, sem subdomínio (acesso direto em dev)
    """

    async def dispatch(self, request: Request, call_next):
        # Deixa preflight CORS passar sem tentar resolver tenant
        if request.method == "OPTIONS":
            return await call_next(request)

        # Webhooks externos (Asaas) não vêm com subdomínio nem header.
        # Eles se autenticam via token no path. Pula resolução de tenant aqui.
        # Restrito ao prefixo conhecido pra não vazar acesso a futuras rotas
        # debaixo de /webhooks/ que possam exigir tenant.
        if (
            request.url.path.startswith("/api/v1/financial/webhooks/asaas/")
            or request.url.path.startswith("/api/v1/subscription/webhooks/platform/")
            or request.url.path.startswith("/api/v1/auth/")
            or request.url.path.startswith("/api/v1/subscription/")
            or request.url.path.startswith("/api/v1/public/")
            or request.url.path == "/api/v1/contracts/webhook/docuseal"
        ):
            request.state.tenant = None
            request.state.subdomain = None
            return await call_next(request)

        # Fallback para header customizado — permite chamadas SPA/dev sem subdomínio no Host
        explicit = request.headers.get("X-Tenant-Subdomain")

        host = request.headers.get("host", "").split(":")[0]  # remove porta
        parts = host.split(".")

        # Em produção: maria.bazarof.com.br → parts = ["maria", "bazarof", "com", "br"]
        # Em dev:      localhost            → parts = ["localhost"]
        # Em dev IP:   187.127.251.125      → IP literal, NÃO é subdomínio
        if _is_ip_host(host):
            subdomain = explicit  # só usa header X-Tenant-Subdomain
        else:
            subdomain = explicit or (parts[0] if len(parts) > 1 else None)

        request.state.tenant = None
        request.state.subdomain = subdomain

        # Subdomínio reservado ou ausente: não resolve tenant
        if not subdomain or subdomain in settings.RESERVED_SUBDOMAINS:
            return await call_next(request)

        # Importação local para evitar circular import na inicialização
        from app.database import system_session
        from app.models.tenant import Tenant, SubscriptionStatus

        try:
            with system_session() as session:
                # INACTIVE entra na busca (não é mais 404): a escola com trial
                # vencido precisa conseguir carregar o painel, cadastrar CPF/CNPJ
                # e pagar. O bloqueio é feito abaixo, por rota.
                tenant = session.exec(
                    select(Tenant).where(
                        Tenant.subdomain == subdomain,
                        Tenant.is_active == True,
                        Tenant.subscription_status.in_([  # type: ignore[attr-defined]
                            SubscriptionStatus.TRIAL,
                            SubscriptionStatus.ACTIVE,
                            SubscriptionStatus.INACTIVE,
                        ]),
                    )
                ).first()
        except Exception:
            return JSONResponse(
                status_code=503,
                content={"detail": "Serviço temporariamente indisponível. Tente novamente."},
            )

        if not tenant:
            return JSONResponse(
                status_code=404,
                content={"detail": f"Tenant '{subdomain}' não encontrado ou inativo."},
            )

        # Assinatura bloqueada (trial vencido ou INACTIVE): 402 com
        # code='subscription_required' — o frontend redireciona p/ /app/upgrade.
        # A checagem de trial vencido aqui cobre o intervalo até expire_trials
        # rodar (02:00). Rotas de blocked_path_allowed() continuam liberadas para a
        # escola conseguir completar o cadastro (CPF/CNPJ) e falar com o suporte;
        # /auth/ e /subscription/ já passaram lá em cima sem resolver tenant.
        if subscription_blocked(tenant) and not blocked_path_allowed(request.url.path):
            # Fora da API (site SSR /artigos/ etc.): mantém o 404 de antes —
            # visitante/robô de busca não deve ver "assinatura inativa".
            if not request.url.path.startswith("/api/"):
                return JSONResponse(
                    status_code=404,
                    content={"detail": f"Tenant '{subdomain}' não encontrado ou inativo."},
                )
            return JSONResponse(
                status_code=402,
                content={
                    "detail": "A assinatura desta escola está inativa.",
                    "code": "subscription_required",
                },
            )

        request.state.tenant = tenant
        return await call_next(request)


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """
    Limita o tamanho do body por request via header Content-Length.

    Defesa contra DoS por payload gigante: sem isso, cliente manda 1GB de JSON
    e o backend tenta parsear tudo em memória antes de qualquer validação
    Pydantic (que tem max_length por campo, mas só DEPOIS do parse).

    Estratégia:
      - JSON / texto: limite default (1 MB). Cobre 99% dos endpoints CRUD.
      - Multipart (upload de arquivo): limite mais alto (10 MB). Casos legítimos
        de upload de PDF de contrato (até 5 MB) e imagem (até 5 MB) cabem.
        O endpoint ainda valida tamanho exato + magic bytes via validate_upload.

    Header Content-Length é confiável quando vem — clientes HTTP padrão sempre
    enviam. Streaming sem Content-Length (transfer-encoding: chunked) é raro em
    requisições autenticadas; quando ocorre, o limite é aplicado pelo proxy
    reverso (Caddy `request_body max_size` na infra).
    """

    DEFAULT_LIMIT = 1 * 1024 * 1024            # 1 MB para JSON/form
    MULTIPART_LIMIT = 10 * 1024 * 1024          # 10 MB para upload

    async def dispatch(self, request: Request, call_next):
        # Health/OPTIONS não têm body útil — pula a checagem
        if request.method in ("GET", "HEAD", "OPTIONS", "DELETE"):
            return await call_next(request)

        content_length = request.headers.get("content-length")
        if content_length is None:
            # Sem header — deixa Starlette/Caddy decidirem. Não bloqueia pra
            # não quebrar webhooks legítimos com transfer-encoding: chunked.
            return await call_next(request)

        try:
            size = int(content_length)
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={"detail": "Content-Length inválido."},
            )

        content_type = (request.headers.get("content-type") or "").lower()
        is_multipart = content_type.startswith("multipart/")
        limit = self.MULTIPART_LIMIT if is_multipart else self.DEFAULT_LIMIT

        if size > limit:
            limit_mb = limit // (1024 * 1024)
            return JSONResponse(
                status_code=413,
                content={"detail": f"Payload muito grande. Limite: {limit_mb} MB."},
            )

        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Injeta headers de segurança em TODA resposta HTTP.

    - X-Content-Type-Options: nosniff — bloqueia MIME sniffing por browsers.
    - X-Frame-Options: DENY — antifurto de clickjacking em qualquer página.
      Bazarof não tem caso de uso de embed em iframe; quando precisar (ex:
      DocuSeal incorporado), trocar pra SAMEORIGIN ou usar CSP frame-ancestors.
    - Referrer-Policy — não vaza URL completa pra origens externas (querystring
      pode conter token de verificação de email/reset de senha).
    - Permissions-Policy — desativa câmera/microfone/geolocation/payment APIs
      no browser; nenhum recurso da plataforma usa, então fechar é seguro.
    - Strict-Transport-Security — só em produção. Em dev local sem TLS, HSTS
      no localhost faria o browser recusar HTTP futuro.

    - Content-Security-Policy — mitigação principal de XSS. Restringe origens
      de scripts/imagens/iframes. style-src com 'unsafe-inline' porque Tailwind
      e SvelteKit SSR injetam style attrs/blocks inline (refactor pra nonce
      seria custoso e arrisca quebrar build). script-src 'self' bloqueia XSS
      injetado em campos de texto (StudentNote, bio, comentários etc.).

      Origens externas autorizadas: DocuSeal embed (assinatura de contrato),
      YouTube e Google Maps (iframes do Site Vitrine de cada tenant).
    """

    @staticmethod
    def _build_csp() -> str:
        """Constrói o header CSP. Mantido como string em vez de hardcode pra
        permitir ajuste futuro via env vars sem tocar no middleware."""
        directives = [
            "default-src 'self'",
            # script-src precisa de 'unsafe-inline' porque o frontend SvelteKit
            # injeta um <script> bootstrap inline (__sveltekit_*) em todo HTML
            # servido. Sem isso a hydration não roda e a SPA fica estática.
            # XSS em campos de texto livre continua coberto por sanitização
            # HTML (app/utils/sanitization.py, commit 92a35a8). Fechar isso
            # exige configurar kit.csp em modo hash (refactor não-trivial).
            "script-src 'self' 'unsafe-inline'",
            # Tailwind e SvelteKit injetam style inline; sem nonce, precisa unsafe-inline.
            "style-src 'self' 'unsafe-inline'",
            # https: liberal porque tenants embedam fotos próprias (Site Vitrine).
            "img-src 'self' data: blob: https:",
            "font-src 'self' data:",
            # viacep.com.br: API pública usada pra autofill de endereço no
            # form de aluno e nas configurações da escola. Sem isso, fetch
            # cross-origin é bloqueado pelo navegador (mesmo problema do
            # Caddyfile — fix duplicado pra defesa em profundidade).
            "connect-src 'self' https://api.bazarof.com.br https://bazarof.com.br https://viacep.com.br",
            # blob: necessário pra preview de PDF (URL.createObjectURL).
            "frame-src 'self' https://docuseal.bazarof.com.br https://www.youtube.com https://www.google.com https://maps.google.com blob:",
            # Defesa em profundidade contra clickjacking (X-Frame-Options DENY é a primária).
            "frame-ancestors 'none'",
            "form-action 'self'",
            "base-uri 'self'",
            "object-src 'none'",
        ]
        return "; ".join(directives)

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy", self._build_csp()
        )
        if settings.ENVIRONMENT == "production":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response
