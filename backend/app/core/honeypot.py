"""
Honeypot routes — paths comumente probados por scanners (WordPress,
phpMyAdmin, .env leaks) que não existem no Bazarof.

Implementado como middleware leve: intercepta o request ANTES do
routing, loga IP + path + user-agent em formato estruturado, e
devolve 404 normal (sem ser óbvio que é honeypot — atacante não deve
saber que foi flagado).

Trade-offs:
- Scope mínimo: log + 404, sem bloqueio de IP. Risco zero de
  bloquear bot legítimo (Googlebot, Bingbot etc.) ou penalizar
  varreduras de segurança autorizadas.
- Os paths cobrem ~80% das tentativas de probe que aparecem em logs
  reais de produção: WordPress, phpMyAdmin, .env, .git, painéis admin
  genéricos.

Para escalar pra "bloqueia IP após N hits", a infra está pronta — o
log estruturado dá pra construir uma regra em fail2ban ou um worker
Celery que populé blacklist Redis. Deixado pra fase seguinte se vier
abuso real (YAGNI).
"""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.security_log import log_security_event
import logging


# Paths que NUNCA existem legitimamente no Bazarof.
# Match exato OU prefixo (`/wp-` cobre /wp-admin, /wp-content, /wp-login.php
# etc. — economiza enumerar todos os subpaths).
#
# Cobertura expandida cobrindo as 5 categorias mais comuns de probe que
# aparecem em logs de produção (vulnerabilidades.md):
#   1. Dotfiles secretos (.env, .git, .aws, .ssh, .DS_Store)
#   2. PHP comum (WordPress, phpMyAdmin, phpinfo)
#   3. Painéis admin / managers (Tomcat, Jenkins, Spring actuator, Outlook ECP)
#   4. Dumps / backups acidentais (.sql, .zip, .tar.gz)
#   5. APIs internas falsas (/api/v1/internal, /debug — atacante já mapeou v1)
_EXACT = frozenset({
    # Dotfiles e secrets
    "/.env",
    "/.env.local",
    "/.env.production",
    "/.env.dev",
    "/.env.development",
    "/.env.staging",
    "/.git/config",
    "/.git/HEAD",
    "/.gitignore",
    "/.htaccess",
    "/.htpasswd",
    "/.DS_Store",

    # PHP comum / WordPress / painéis
    "/phpinfo.php",
    "/info.php",
    "/test.php",
    "/server-status",
    "/server-info",
    "/admin.php",
    "/administrator/index.php",
    "/xmlrpc.php",
    "/wp-config.php",
    "/wp-config.php.bak",

    # Painéis admin / dashboards genéricos
    # NB: `/admin` NÃO está aqui pra não conflitar com fluxos de admin reais
    # do site (super-admin panel é em subdomínio diferente). Só cobrimos
    # paths que claramente NÃO são nossos: console, manager, etc.
    "/console",
    "/_console",
    "/_admin",
    "/manager",
    "/manager/",
    "/manager/html",

    # Dumps / backups acidentais
    "/backup",
    "/backup.sql",
    "/backup.zip",
    "/dump.sql",
    "/db.sql",
    "/database.sql",
    "/site-backup.tar.gz",

    # APIs internas falsas — atacante já adivinhou que usamos /api/v1
    "/api/v1/internal",
    "/api/v1/internal/",
    "/api/internal",
    "/api/admin",
    "/api/v2/admin",  # se atacante adivinhar v2
    "/_internal",
    "/debug",
    "/debug/vars",

    # Tools comuns de exploração (Exchange ECP — CVE 2022-41040 etc.)
    "/owa/",
    "/exchange/",
    "/ecp/",
})

_PREFIX = (
    # WordPress
    "/wp-",            # /wp-admin, /wp-login.php, /wp-content, /wp-includes
    "/wordpress/",

    # phpMyAdmin / DB
    "/phpmyadmin",
    "/pma/",
    "/mysql/",
    "/myadmin/",
    "/dbadmin/",

    # Dotfiles abrangentes
    "/.git/",
    "/.aws/",
    "/.ssh/",
    "/.svn/",
    "/.hg/",

    # Spring / Java / Jenkins
    "/actuator/",      # Spring Boot endpoints sensíveis (CVE 2022-22965)
    "/jenkins/",
    "/jmx-console/",
    "/web-console/",

    # CGI / scripts antigos
    "/cgi-bin/",
    "/scripts/",

    # CMS comuns que não usamos
    "/drupal/",
    "/joomla/",
    "/magento/",
)


def _is_honeypot(path: str) -> bool:
    if path in _EXACT:
        return True
    return any(path.startswith(p) for p in _PREFIX)


class HoneypotMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if _is_honeypot(path):
            log_security_event(
                "honeypot.hit",
                level=logging.WARNING,
                request=request,
                method=request.method,
            )
            # 404 idêntico ao do FastAPI default. Resposta intencionalmente
            # plana — não dá hint de que o path foi flagado.
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        return await call_next(request)
