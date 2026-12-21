"""
Testes de regras de negócio e race conditions — categorias
"REGRAS DE NEGÓCIO" e "RACE CONDITIONS" do /var/www/vulnerabilidades.md.

Cobre:
  - Anonimização LGPD: requer senha + confirm_text exato
  - OWNER único bloqueado de se anonimizar (deixaria tenant órfão)
  - Export LGPD não vaza dados de outro aluno
  - Anonymize idempotente (chamar 2x não corrompe)

Roda com:
  docker exec bizcore_backend python -m unittest tests.security.test_business_rules -v
"""
import unittest

from sqlmodel import Session, select

from app.models.student import Student, StudentStatus
from app.models.user import User
from tests.security._fixtures import (
    auth_headers_staff,
    auth_headers_student,
    make_client,
    make_engine,
    make_student,
    make_tenant,
    make_user,
)


class LgpdAnonymizationGuardTests(unittest.TestCase):
    """Anonimização exige confirmação dupla."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.student = make_student(
                s, self.tenant.id, email="aluno@x.com",
                full_name="Aluno Real", portal_password="senha1234",
            )
        from app.core.rate_limit import limiter
        limiter.reset()

    def test_anonymize_without_password_rejected(self):
        headers = auth_headers_student(self.student, self.tenant.subdomain)
        r = self.client.post(
            "/api/v1/student-portal/me/anonymize",
            json={"current_password": "", "confirm_text": "anonimizar meus dados"},
            headers=headers,
        )
        self.assertIn(r.status_code, (401, 422))

    def test_anonymize_with_wrong_confirm_text_rejected(self):
        headers = auth_headers_student(self.student, self.tenant.subdomain)
        r = self.client.post(
            "/api/v1/student-portal/me/anonymize",
            json={"current_password": "senha1234", "confirm_text": "errado"},
            headers=headers,
        )
        self.assertEqual(r.status_code, 422)

    def test_anonymize_succeeds_with_correct_inputs(self):
        headers = auth_headers_student(self.student, self.tenant.subdomain)
        r = self.client.post(
            "/api/v1/student-portal/me/anonymize",
            json={"current_password": "senha1234", "confirm_text": "anonimizar meus dados"},
            headers=headers,
        )
        self.assertEqual(r.status_code, 204, r.text)

        # Verifica no banco: PII foi zerada
        with Session(self.engine) as s:
            db_student = s.get(Student, self.student.id)
            self.assertIsNone(db_student.email, "email deveria ter sido removido")
            self.assertTrue(
                db_student.full_name.startswith("[anon-"),
                f"full_name deveria virar placeholder, veio: {db_student.full_name!r}",
            )
            self.assertEqual(db_student.status, StudentStatus.INACTIVE)
            self.assertFalse(db_student.is_active)
            self.assertIsNone(db_student.hashed_password, "portal deveria ter sido desativado")

    def test_anonymize_is_idempotent(self):
        """Chamar 2x não deve corromper estado."""
        headers = auth_headers_student(self.student, self.tenant.subdomain)
        from app.services.lgpd_service import anonymize_student
        with Session(self.engine) as s:
            db_student = s.get(Student, self.student.id)
            anonymize_student(s, db_student)
            s.commit()
            placeholder_first = db_student.full_name

            # Segunda chamada — deve detectar que já anonimizou e nada mudar
            anonymize_student(s, db_student)
            s.commit()
            self.assertEqual(db_student.full_name, placeholder_first)


class LgpdOwnerSingleBlocksAnonTests(unittest.TestCase):
    """OWNER único do tenant não pode se anonimizar (deixaria órfão)."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.owner = make_user(
                s, self.tenant.id, email="owner@x.com", password="senha1234",
            )
        from app.core.rate_limit import limiter
        limiter.reset()

    def test_only_owner_cannot_anonymize(self):
        headers = auth_headers_staff(self.owner, self.tenant.subdomain)
        r = self.client.post(
            "/api/v1/auth/me/anonymize",
            json={
                "password": "senha1234",
                "confirm_text": "anonimizar minha conta",
            },
            headers=headers,
        )
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("proprietário", r.json()["detail"].lower())


class LgpdExportLeakTests(unittest.TestCase):
    """/me/export não vaza dados de outros alunos do mesmo tenant."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.alice = make_student(
                s, self.tenant.id, email="alice@x.com",
                full_name="Alice", portal_password="senha1234",
            )
            self.bob = make_student(
                s, self.tenant.id, email="bob@x.com",
                full_name="Bob Secreto", portal_password="senha1234",
            )

    def test_alice_export_does_not_include_bob_data(self):
        import json
        headers = auth_headers_student(self.alice, self.tenant.subdomain)
        r = self.client.get(
            "/api/v1/student-portal/me/export",
            headers=headers,
        )
        self.assertEqual(r.status_code, 200, r.text)
        body_str = json.dumps(r.json())
        self.assertNotIn("Bob Secreto", body_str)
        self.assertNotIn("bob@x.com", body_str)
        # Confirma que Alice aparece (sanity)
        self.assertIn("Alice", body_str)


class CrossTenantAnonymizeAttemptTests(unittest.TestCase):
    """Aluno do tenant A não pode anonimizar aluno do tenant B."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant_a = make_tenant(s, subdomain="alpha")
            self.tenant_b = make_tenant(s, subdomain="beta")
            self.alice = make_student(
                s, self.tenant_a.id, email="alice@a.com",
                full_name="Alice", portal_password="senha1234",
            )
            self.bob = make_student(
                s, self.tenant_b.id, email="bob@b.com",
                full_name="Bob", portal_password="senha1234",
            )
        from app.core.rate_limit import limiter
        limiter.reset()

    def test_alice_token_in_b_subdomain_cannot_anonymize(self):
        # Alice tenta operar no subdomain B
        headers = auth_headers_student(self.alice, self.tenant_b.subdomain)
        r = self.client.post(
            "/api/v1/student-portal/me/anonymize",
            json={
                "current_password": "senha1234",
                "confirm_text": "anonimizar meus dados",
            },
            headers=headers,
        )
        # C3 do get_current_student bloqueia
        self.assertIn(r.status_code, (401, 403, 404))

        # Confirma que Bob continua intacto no banco
        with Session(self.engine) as s:
            db_bob = s.get(Student, self.bob.id)
            self.assertEqual(db_bob.full_name, "Bob")
            self.assertEqual(db_bob.email, "bob@b.com")


if __name__ == "__main__":
    unittest.main()
