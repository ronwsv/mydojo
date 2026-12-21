"""
Testes de integração — módulo Students.

Testa os endpoints HTTP reais:
  GET    /api/v1/students/
  POST   /api/v1/students/
  GET    /api/v1/students/{id}
  PATCH  /api/v1/students/{id}
  POST   /api/v1/students/enroll
  GET    /api/v1/students/{id}/materials
  POST   /api/v1/students/{id}/materials
  DELETE /api/v1/students/{id}/materials/{mid}

Roda com:
  docker exec mydojo_backend python -m unittest tests.integration.test_students_integration -v
"""

import unittest
from datetime import date

from sqlmodel import Session

from app.models.student import ContractType, StudentStatus
from app.models.tenant import SubscriptionStatus, Tenant
from tests.payloads import STUDENT_REQUIRED
from tests.integration.conftest_helpers import (
    TEST_PASSWORD,
    TEST_SUBDOMAIN,
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_student,
    seed_tenant,
    seed_user,
    teardown_client,
)


def _fake_tenant(tenant_id: int, subdomain: str = TEST_SUBDOMAIN) -> Tenant:
    return Tenant(
        id=tenant_id,
        name="t",
        subdomain=subdomain,
        contact_email=f"x@{subdomain}.com",
        is_active=True,
        subscription_status=SubscriptionStatus.ACTIVE,
    )


class TestStudentList(unittest.TestCase):
    """GET /api/v1/students/"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            seed_student(s, tenant.id, email="a1@t.com")
            seed_student(s, tenant.id, email="a2@t.com")
            self.tenant_id = tenant.id
            self.user_id = user.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_list_requires_auth(self):
        resp = self.client.get(
            "/api/v1/students/",
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)

    def test_list_returns_own_tenant_students(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/students/", headers=headers)
        self.assertEqual(resp.status_code, 200)
        emails = [s["email"] for s in resp.json()["items"]]
        self.assertIn("a1@t.com", emails)
        self.assertIn("a2@t.com", emails)

    def test_list_does_not_return_other_tenant_students(self):
        with Session(self.engine) as s:
            other_tenant = seed_tenant(s, subdomain="outro")
            seed_student(s, other_tenant.id, email="outro@outro.com")
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/students/", headers=headers)
        self.assertEqual(resp.status_code, 200)
        emails = [s["email"] for s in resp.json()["items"]]
        self.assertNotIn("outro@outro.com", emails)

    def test_list_status_filter(self):
        with Session(self.engine) as s:
            paused = seed_student(s, self.tenant_id, email="pausado@t.com")
            paused.status = StudentStatus.PAUSED
            s.add(paused)
            s.commit()
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/students/?status=paused", headers=headers)
        self.assertEqual(resp.status_code, 200)
        statuses = [s["status"] for s in resp.json()["items"]]
        self.assertEqual(statuses, ["paused"])


class TestStudentCRUD(unittest.TestCase):
    """POST/GET/PATCH /api/v1/students/"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            self.tenant_id = tenant.id
            self.user_id = user.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def _create_payload(self, email="novo@t.com"):
        return {
            **STUDENT_REQUIRED,
            "full_name": "Aluno Novo",
            "email": email,
            "modality": "jiu_jitsu",
            "belt": "branca",
            "contract_type": "monthly",
            "monthly_value": 400.0,
            "billing_day": 10,
        }

    def test_create_success(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post("/api/v1/students/", json=self._create_payload(), headers=headers)
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["tenant_id"], self.tenant_id)
        self.assertEqual(body["email"], "novo@t.com")

    def test_create_duplicate_email_same_tenant(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        self.client.post("/api/v1/students/", json=self._create_payload(), headers=headers)
        resp = self.client.post("/api/v1/students/", json=self._create_payload(), headers=headers)
        self.assertEqual(resp.status_code, 409)

    def test_create_same_email_different_tenant_allowed(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            other_user = seed_user(s, other.id, email="owner@outro.com")
            other_id = other.id
            other_user_id = other_user.id
        # Primeiro cria no tenant principal
        headers_a = auth_headers(self.user_id, self.tenant_id)
        self.client.post("/api/v1/students/", json=self._create_payload(email="shared@t.com"), headers=headers_a)
        # Agora cria com o mesmo email no outro tenant
        patch_tenant(self, _fake_tenant(other_id, subdomain="outro"))
        headers_b = auth_headers(other_user_id, other_id)
        resp = self.client.post("/api/v1/students/", json=self._create_payload(email="shared@t.com"), headers=headers_b)
        self.assertEqual(resp.status_code, 201)

    def test_get_student_success(self):
        with Session(self.engine) as s:
            student = seed_student(s, self.tenant_id)
            student_id = student.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get(f"/api/v1/students/{student_id}", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], student_id)

    def test_get_student_cross_tenant_denied(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            student = seed_student(s, other.id, email="deles@outro.com")
            student_id = student.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get(f"/api/v1/students/{student_id}", headers=headers)
        self.assertEqual(resp.status_code, 404)

    def test_get_student_not_found(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/students/99999", headers=headers)
        self.assertEqual(resp.status_code, 404)

    def test_update_student_success(self):
        with Session(self.engine) as s:
            student = seed_student(s, self.tenant_id)
            student_id = student.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.patch(
            f"/api/v1/students/{student_id}",
            json={"full_name": "Nome Atualizado"},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["full_name"], "Nome Atualizado")

    def test_update_cross_tenant_denied(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            student = seed_student(s, other.id, email="deles@outro.com")
            student_id = student.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.patch(
            f"/api/v1/students/{student_id}",
            json={"full_name": "Tentativa"},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 404)


class TestStudentEnroll(unittest.TestCase):
    """POST /api/v1/students/enroll"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            self.tenant_id = tenant.id
            self.user_id = user.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def _enroll_payload(self, student_id=None, email="novo@t.com"):
        payload = {
            "modality": "jiu_jitsu",
            "belt": "azul",
            "start_date": str(date.today()),
            "weekly_frequency": 2,
            "contract_type": "monthly",
            "monthly_value": 500.0,
            "billing_day": 10,
            "first_due_date": str(date.today()),
            "billing_type": "MANUAL",
            "num_invoices": 2,
        }
        if student_id:
            payload["student_id"] = student_id
        else:
            payload.update(STUDENT_REQUIRED, full_name="Aluno Matrícula", email=email)
        return payload

    def test_enroll_new_student(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post("/api/v1/students/enroll", json=self._enroll_payload(), headers=headers)
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertIn("student", body)
        self.assertIn("invoices_created", body)
        self.assertEqual(len(body["invoices_created"]), 2)

    def test_enroll_existing_student_by_id(self):
        with Session(self.engine) as s:
            student = seed_student(s, self.tenant_id, email="existente@t.com")
            student_id = student.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            "/api/v1/students/enroll",
            json=self._enroll_payload(student_id=student_id),
            headers=headers,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["student"]["id"], student_id)

    def test_enroll_missing_name_for_new_student(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        payload = self._enroll_payload()
        # Remove full_name que seria obrigatório para novo aluno
        # (não tem student_id, não tem full_name)
        resp = self.client.post("/api/v1/students/enroll", json=payload, headers=headers)
        # Primeiro sucesso; agora tenta sem full_name e sem student_id
        payload2 = {k: v for k, v in payload.items() if k not in ("full_name", "student_id")}
        resp2 = self.client.post("/api/v1/students/enroll", json=payload2, headers=headers)
        self.assertIn(resp2.status_code, [400, 422])


class TestStudentMaterials(unittest.TestCase):
    """GET/POST/DELETE /api/v1/students/{id}/materials"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            student = seed_student(s, tenant.id)
            self.tenant_id = tenant.id
            self.user_id = user.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_create_material_success(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            f"/api/v1/students/{self.student_id}/materials",
            json={"title": "Exercício Unit 5", "url": "https://drive.google.com/file/abc"},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["title"], "Exercício Unit 5")
        self.assertEqual(body["student_id"], self.student_id)

    def test_create_material_invalid_url(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            f"/api/v1/students/{self.student_id}/materials",
            json={"title": "Teste", "url": "isso-nao-e-uma-url"},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 422)

    def test_list_materials_returns_only_own_tenant(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            other_student = seed_student(s, other.id, email="deles@outro.com")
            other_student_id = other_student.id
        # Cria material no tenant principal
        headers = auth_headers(self.user_id, self.tenant_id)
        self.client.post(
            f"/api/v1/students/{self.student_id}/materials",
            json={"title": "Meu material", "url": "https://example.com/a"},
            headers=headers,
        )
        # Tenta listar materiais do aluno de outro tenant — deve 404
        resp = self.client.get(
            f"/api/v1/students/{other_student_id}/materials",
            headers=headers,
        )
        self.assertEqual(resp.status_code, 404)

    def test_delete_material(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        create_resp = self.client.post(
            f"/api/v1/students/{self.student_id}/materials",
            json={"title": "Para deletar", "url": "https://example.com/del"},
            headers=headers,
        )
        mid = create_resp.json()["id"]
        del_resp = self.client.delete(
            f"/api/v1/students/{self.student_id}/materials/{mid}",
            headers=headers,
        )
        self.assertEqual(del_resp.status_code, 204)
        # Confirma que sumiu
        list_resp = self.client.get(f"/api/v1/students/{self.student_id}/materials", headers=headers)
        ids = [m["id"] for m in list_resp.json()]
        self.assertNotIn(mid, ids)


if __name__ == "__main__":
    unittest.main()
