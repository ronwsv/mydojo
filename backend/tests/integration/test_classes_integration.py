"""
Testes de integração — Turmas coletivas + chamada.

  POST   /api/v1/classes/
  GET    /api/v1/classes/{id}
  POST   /api/v1/classes/{id}/students
  POST   /api/v1/classes/{id}/attendance   (upsert)
  GET    /api/v1/classes/{id}/attendance?date=
  DELETE /api/v1/classes/{id}              (bloqueado com histórico)

Roda com:
  docker exec mydojo_backend python -m unittest tests.integration.test_classes_integration -v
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


class TestClasses(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            owner = seed_user(s, tenant.id, role=UserRole.OWNER, email="owner@t.com")
            teacher = seed_user(s, tenant.id, role=UserRole.TEACHER, email="teacher@t.com")
            a1 = seed_student(s, tenant.id, email="a1@t.com")
            a2 = seed_student(s, tenant.id, email="a2@t.com")
            self.tenant_id = tenant.id
            self.owner_id = owner.id
            self.teacher_id = teacher.id
            self.a1 = a1.id
            self.a2 = a2.id
        patch_tenant(self, _fake_tenant(self.tenant_id))
        self.headers = auth_headers(self.owner_id, self.tenant_id)

    def tearDown(self):
        teardown_client(self.engine)

    def _create_class(self) -> int:
        resp = self.client.post(
            "/api/v1/classes/",
            json={"name": "JJ Iniciantes", "modality": "jiu_jitsu", "teacher_id": self.teacher_id,
                  "weekday": 0, "start_time": "19:00:00"},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        return resp.json()["id"]

    def test_requires_auth(self):
        resp = self.client.get("/api/v1/classes/", headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN})
        self.assertEqual(resp.status_code, 401)

    def test_create_and_roster_flow(self):
        cid = self._create_class()

        # Roster começa vazio
        resp = self.client.get(f"/api/v1/classes/{cid}", headers=self.headers)
        self.assertEqual(resp.json()["student_count"], 0)

        # Matricula 2 alunos
        resp = self.client.post(
            f"/api/v1/classes/{cid}/students",
            json={"student_ids": [self.a1, self.a2]},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        self.assertEqual(resp.json()["student_count"], 2)

        # Re-matricular o mesmo aluno é idempotente (não duplica)
        resp = self.client.post(
            f"/api/v1/classes/{cid}/students",
            json={"student_ids": [self.a1]},
            headers=self.headers,
        )
        self.assertEqual(resp.json()["student_count"], 2)

    def test_add_student_from_other_tenant_rejected(self):
        cid = self._create_class()
        resp = self.client.post(
            f"/api/v1/classes/{cid}/students",
            json={"student_ids": [99999]},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 400)

    def test_chamada_upsert(self):
        cid = self._create_class()
        self.client.post(
            f"/api/v1/classes/{cid}/students",
            json={"student_ids": [self.a1, self.a2]},
            headers=self.headers,
        )

        # Chamada: a1 presente, a2 falta
        resp = self.client.post(
            f"/api/v1/classes/{cid}/attendance",
            json={"class_date": "2026-12-29", "records": [
                {"student_id": self.a1, "present": True},
                {"student_id": self.a2, "present": False},
            ]},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        by_id = {r["student_id"]: r["present"] for r in resp.json()["records"]}
        self.assertEqual(by_id, {self.a1: True, self.a2: False})

        # Refazer a chamada do MESMO dia atualiza (upsert), não duplica
        resp = self.client.post(
            f"/api/v1/classes/{cid}/attendance",
            json={"class_date": "2026-12-29", "records": [
                {"student_id": self.a2, "present": True},
            ]},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)

        resp = self.client.get(
            f"/api/v1/classes/{cid}/attendance?date=2026-12-29", headers=self.headers
        )
        by_id = {r["student_id"]: r["present"] for r in resp.json()["records"]}
        self.assertEqual(by_id[self.a1], True)
        self.assertEqual(by_id[self.a2], True)  # atualizado de False → True
        self.assertEqual(len(by_id), 2)         # sem duplicata

    def test_chamada_rejects_non_enrolled(self):
        cid = self._create_class()
        self.client.post(
            f"/api/v1/classes/{cid}/students", json={"student_ids": [self.a1]}, headers=self.headers
        )
        resp = self.client.post(
            f"/api/v1/classes/{cid}/attendance",
            json={"class_date": "2026-12-29", "records": [{"student_id": self.a2, "present": True}]},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 400)

    def test_delete_blocked_with_attendance(self):
        cid = self._create_class()
        self.client.post(
            f"/api/v1/classes/{cid}/students", json={"student_ids": [self.a1]}, headers=self.headers
        )
        self.client.post(
            f"/api/v1/classes/{cid}/attendance",
            json={"class_date": "2026-12-29", "records": [{"student_id": self.a1, "present": True}]},
            headers=self.headers,
        )
        resp = self.client.delete(f"/api/v1/classes/{cid}", headers=self.headers)
        self.assertEqual(resp.status_code, 409)

    def test_delete_ok_without_attendance(self):
        cid = self._create_class()
        resp = self.client.delete(f"/api/v1/classes/{cid}", headers=self.headers)
        self.assertEqual(resp.status_code, 204)


if __name__ == "__main__":
    unittest.main()
