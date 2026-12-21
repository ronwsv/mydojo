"""
Testes de controle de acesso — categoria "CONTROLE DE ACESSO" do
/var/www/vulnerabilidades.md.

Cobre:
  - Requisição sem autenticação → 401
  - Token de outro tenant tentando acessar recurso → 404 (isolamento total)
  - IDOR: trocar ID por outro tenant — não vaza nem 403 (404 é melhor)
  - Role inferior tentando ação de role superior → 403

Roda com:
  docker exec bizcore_backend python -m unittest tests.security.test_access_control -v
"""
import unittest

from sqlmodel import Session

from app.models.user import UserRole
from tests.security._fixtures import (
    auth_headers_staff,
    auth_headers_student,
    make_client,
    make_engine,
    make_student,
    make_tenant,
    make_user,
)


class UnauthenticatedRequestTests(unittest.TestCase):
    """Endpoints protegidos sem token devem retornar 401."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            t = make_tenant(s)
        self.headers_only_tenant = {"X-Tenant-Subdomain": t.subdomain}

    def test_list_students_without_auth(self):
        r = self.client.get("/api/v1/students", headers=self.headers_only_tenant)
        self.assertIn(r.status_code, (401, 403))

    def test_create_student_without_auth(self):
        r = self.client.post(
            "/api/v1/students",
            json={"full_name": "X", "email": "x@x.com"},
            headers=self.headers_only_tenant,
        )
        self.assertIn(r.status_code, (401, 403))

    def test_student_me_export_without_auth(self):
        r = self.client.get(
            "/api/v1/student-portal/me/export",
            headers=self.headers_only_tenant,
        )
        self.assertIn(r.status_code, (401, 403))

    def test_staff_me_export_without_auth(self):
        r = self.client.get(
            "/api/v1/auth/me/export",
            headers=self.headers_only_tenant,
        )
        self.assertIn(r.status_code, (401, 403))


class CrossTenantIsolationTests(unittest.TestCase):
    """Token do tenant A não pode ler/editar recursos do tenant B."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant_a = make_tenant(s, subdomain="alpha")
            self.tenant_b = make_tenant(s, subdomain="beta")
            self.user_a = make_user(s, self.tenant_a.id, email="owner@alpha.com")
            self.user_b = make_user(s, self.tenant_b.id, email="owner@beta.com")
            self.student_b = make_student(
                s, self.tenant_b.id, email="aluno@beta.com", full_name="Aluno do B"
            )

    def test_user_a_cannot_read_student_of_b(self):
        # User A com token de A tenta GET student do B
        headers = auth_headers_staff(self.user_a, self.tenant_a.subdomain)
        r = self.client.get(
            f"/api/v1/students/{self.student_b.id}",
            headers=headers,
        )
        # 404 é o melhor — não vaza existência. 403 também aceitável.
        self.assertIn(r.status_code, (403, 404))

    def test_user_a_cannot_update_student_of_b(self):
        headers = auth_headers_staff(self.user_a, self.tenant_a.subdomain)
        r = self.client.patch(
            f"/api/v1/students/{self.student_b.id}",
            json={"full_name": "Hijacked"},
            headers=headers,
        )
        self.assertIn(r.status_code, (403, 404))

    def test_user_a_cannot_delete_student_of_b(self):
        headers = auth_headers_staff(self.user_a, self.tenant_a.subdomain)
        r = self.client.delete(
            f"/api/v1/students/{self.student_b.id}",
            headers=headers,
        )
        self.assertIn(r.status_code, (403, 404))

    def test_user_a_listing_does_not_include_student_b(self):
        headers = auth_headers_staff(self.user_a, self.tenant_a.subdomain)
        r = self.client.get("/api/v1/students", headers=headers)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        items = body if isinstance(body, list) else body.get("items", [])
        student_b_id = self.student_b.id
        for item in items:
            self.assertNotEqual(item["id"], student_b_id, "student do tenant B vazou na lista do A")


class RoleEscalationTests(unittest.TestCase):
    """Role inferior (TEACHER) não pode chamar endpoint de OWNER."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.teacher = make_user(
                s, self.tenant.id, email="teacher@x.com", role=UserRole.TEACHER
            )

    def test_teacher_cannot_create_user(self):
        headers = auth_headers_staff(self.teacher, self.tenant.subdomain)
        r = self.client.post(
            "/api/v1/users",
            json={
                "email": "novo@x.com",
                "full_name": "Novo",
                "password": "test1234",
                "role": "admin",
            },
            headers=headers,
        )
        # OwnerOrAdmin dep → 403
        self.assertEqual(r.status_code, 403)


class StudentPortalIsolationTests:
    """Aluno do tenant A não pode acessar dados do aluno do tenant B."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant_a = make_tenant(s, subdomain="alpha")
            self.tenant_b = make_tenant(s, subdomain="beta")
            self.student_a = make_student(
                s, self.tenant_a.id, email="aluno@alpha.com",
                full_name="Aluno A", portal_password="senha1234",
            )
            self.student_b = make_student(
                s, self.tenant_b.id, email="aluno@beta.com",
                full_name="Aluno B", portal_password="senha1234",
            )


class StudentPortalIsolationTestsImpl(StudentPortalIsolationTests, unittest.TestCase):
    """Wrap pra rodar como unittest mantendo o helper acima reutilizável."""

    def test_student_a_token_cannot_get_student_b_profile(self):
        # Aluno A apresenta token no subdomain B — middleware deve barrar
        # (token tem tenant_id != tenant resolvido)
        headers = auth_headers_student(self.student_a, self.tenant_b.subdomain)
        r = self.client.get("/api/v1/student-portal/me", headers=headers)
        self.assertIn(r.status_code, (401, 403, 404))


if __name__ == "__main__":
    unittest.main()
