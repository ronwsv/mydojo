from fastapi import APIRouter, Depends

from app.api.v1.endpoints import auth, tenants, students, financial, schedule, site_content, site_posts, dashboard, notifications, users, reports, student_portal, ai_feedback, tasks, contracts, public_signup, contract_modalities, admin, asaas_settings, controllership, platform_controllership, admin_notifications, crm, subscription, support, certificates, platform_blog, inbound_email, classes, graduation

from app.api.deps import require_role
from app.models.user import UserRole

api_router = APIRouter()

# Contador (ACCOUNTANT) só lê o financeiro: nos módulos abaixo o menu já o esconde,
# e aqui a API passa a recusar também (403). Só routers sem rota pública entram aqui;
# contracts/certificates (que têm webhook/link público) usam StaffUser por rota.
_STAFF = [Depends(require_role(UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER))]

# Módulo 1: Auth + Multi-tenant
api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(tenants.router, prefix="/tenants", tags=["Tenants"])

# Módulo 2: Gestão de Alunos
api_router.include_router(students.router, prefix="/students", tags=["Alunos"], dependencies=_STAFF)

# Módulo 27: Turmas coletivas + chamada (frequência esportiva)
api_router.include_router(classes.router, prefix="/classes", tags=["Turmas"], dependencies=_STAFF)

# Módulo 28: Graduação (escada configurável + histórico + promoção + elegibilidade)
api_router.include_router(graduation.router, prefix="/graduation", tags=["Graduação"], dependencies=_STAFF)

# Módulo 3: Financeiro
api_router.include_router(financial.router, prefix="/financial", tags=["Financeiro"])

# Módulo 4: Agenda
api_router.include_router(schedule.router, prefix="/schedule", tags=["Agenda"], dependencies=_STAFF)

# Módulo 5: Site Vitrine
api_router.include_router(site_content.router, prefix="/site", tags=["Site Vitrine"])
api_router.include_router(site_posts.router, prefix="/site/posts", tags=["Site — Artigos"])

# Módulo 6: Dashboard / Relatórios
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["Dashboard"], dependencies=_STAFF)

# Módulo 7: Notificações
api_router.include_router(notifications.router, prefix="/notifications", tags=["Notificações"], dependencies=_STAFF)

# Módulo 8: Gestão de Usuários
api_router.include_router(users.router, prefix="/users", tags=["Usuários"])

# Módulo 9: Relatórios Exportáveis
api_router.include_router(reports.router, prefix="/reports", tags=["Relatórios"], dependencies=_STAFF)

# Módulo 10: Área do Aluno
api_router.include_router(student_portal.router, prefix="/student-portal", tags=["Área do Aluno"])

# Módulo 11: IA para Feedbacks Pós-Aula
api_router.include_router(ai_feedback.router, prefix="/ai", tags=["IA — Feedbacks"], dependencies=_STAFF)

# Módulo 12: Tarefas Agendadas
api_router.include_router(tasks.router, prefix="/tasks", tags=["Tarefas Agendadas"])

# Módulo 13: Contratos
api_router.include_router(contracts.router, prefix="/contracts", tags=["Contratos"])

# Módulo 14: Auto Cadastro Público
api_router.include_router(public_signup.router, prefix="/public", tags=["Auto Cadastro"])

# Módulo 15: Modalidades de Contrato
api_router.include_router(contract_modalities.router, prefix="/contract-modalities", tags=["Modalidades de Contrato"])

# Módulo 16: Painel Super-Admin (cross-tenant)
api_router.include_router(admin.router, prefix="/admin", tags=["Super-Admin"])

# Módulo 17: Onboarding Asaas (conta da escola)
api_router.include_router(asaas_settings.router, prefix="/asaas", tags=["Asaas (Escola)"])

# Módulo 18: Controladoria intra-tenant (DRE da escola)
api_router.include_router(controllership.router, prefix="/financial/controllership", tags=["Controladoria (Escola)"])

# Módulo 19: Controladoria da plataforma (auth do contador + DRE + despesas)
api_router.include_router(platform_controllership.router, prefix="/admin", tags=["Controladoria (Plataforma)"])

# Módulo 20: Templates globais de notificação (Super-Admin)
api_router.include_router(admin_notifications.router, prefix="/admin", tags=["Notificações (Plataforma)"])

# Módulo 21: CRM — Funil de Vendas
api_router.include_router(crm.router, prefix="/crm", tags=["CRM"], dependencies=_STAFF)

# Módulo 22: Assinatura — Upgrade de Plano + Webhook da Plataforma
api_router.include_router(subscription.router, prefix="/subscription", tags=["Assinatura"])

# Módulo 23: Suporte interno — tickets dos usuários para a plataforma
api_router.include_router(support.router, prefix="/support", tags=["Suporte"])

# Módulo 24: Certificados de conclusão
api_router.include_router(certificates.router, prefix="/certificates", tags=["Certificados"])

# Módulo 25: Blog da plataforma (mydojo.com.br/blog) — editor do super-admin + leitura pública
api_router.include_router(platform_blog.admin_router, prefix="/admin/blog", tags=["Blog (Plataforma)"])
api_router.include_router(platform_blog.public_router, prefix="/public/blog", tags=["Blog (Plataforma)"])

# Módulo 26: e-mail recebido em @mydojo.com.br (Resend Receiving) → encaminhado ao Gmail
api_router.include_router(inbound_email.router, prefix="/public/inbound-email", tags=["E-mail recebido"])

