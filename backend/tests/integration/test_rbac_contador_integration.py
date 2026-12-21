"""
Testes de integração — o contador (ACCOUNTANT) só lê o financeiro.

A API recusa (403) o contador nos módulos operacionais; dono, admin e professor seguem
com acesso, e as rotas públicas continuam públicas.

Roda com:
  docker compose -f docker-compose.dev.yml exec backend python -m unittest tests.integration.test_rbac_contador_integration -v
"""

import unittest

from sqlmodel import Session

from app.models.tenant import SubscriptionStatus, Tenant
from app.models.user import UserRole
from tests.integration.conftest_helpers import (
    TEST_SUBDOMAIN,
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_tenant,
    seed_user,
    teardown_client,
)

API = "/api/v1"

# Rotas de leitura de cada módulo operacional que o contador não deve alcançar.
BLOCKED_FOR_ACCOUNTANT = [
    "/students/",
    "/schedule/lessons/",
    "/dashboard/overview",
    "/crm/",
    "/notifications/logs",
    "/contracts/",
    "/certificates/",
]


class TestAccountantBlocked(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            self.tenant_id = tenant.id
            self.users = {
                role: seed_user(s, tenant.id, role=role, email=f"{role.value}@escola-teste.com").id
                for role in (UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER, UserRole.ACCOUNTANT)
            }
        patch_tenant(self, Tenant(
            id=self.tenant_id, name="t", subdomain=TEST_SUBDOMAIN, contact_email="x@x.com",
            is_active=True, subscription_status=SubscriptionStatus.ACTIVE,
        ))

    def tearDown(self):
        teardown_client(self.engine)

    def _get(self, role, path):
        return self.client.get(API + path, headers=auth_headers(self.users[role], self.tenant_id))

    def test_accountant_gets_403_on_operational_modules(self):
        for path in BLOCKED_FOR_ACCOUNTANT:
            self.assertEqual(self._get(UserRole.ACCOUNTANT, path).status_code, 403, path)

    def test_accountant_cannot_write_either(self):
        h = auth_headers(self.users[UserRole.ACCOUNTANT], self.tenant_id)
        r = self.client.post(f"{API}/students/", headers=h, json={"full_name": "Aluno X"})
        self.assertEqual(r.status_code, 403)

    def test_owner_admin_teacher_keep_access(self):
        for role in (UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER):
            for path in ("/students/", "/schedule/lessons/", "/contracts/"):
                self.assertEqual(self._get(role, path).status_code, 200, f"{role.value} {path}")

    def test_accountant_keeps_financial_read_and_own_profile(self):
        self.assertEqual(self._get(UserRole.ACCOUNTANT, "/financial/invoices/").status_code, 200)
        self.assertEqual(self._get(UserRole.ACCOUNTANT, "/financial/controllership/dre").status_code, 200)
        self.assertEqual(self._get(UserRole.ACCOUNTANT, "/tenants/me").status_code, 200)

    def test_unauthenticated_is_still_401(self):
        r = self.client.get(f"{API}/students/", headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN})
        self.assertEqual(r.status_code, 401)

    def test_public_certificate_link_stays_public(self):
        """Rota pública não pode ter sido pega pela troca de CurrentUser -> StaffUser."""
        r = self.client.get(f"{API}/certificates/public/token-inexistente/download")
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
