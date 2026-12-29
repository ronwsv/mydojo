"""
Testes de integração — módulo Schedule.

Testa os endpoints HTTP reais:
  GET  /api/v1/schedule/lessons/
  POST /api/v1/schedule/lessons/
  GET  /api/v1/schedule/lessons/{id}
  PATCH /api/v1/schedule/lessons/{id}
  POST /api/v1/schedule/lessons/{id}/complete
  POST /api/v1/schedule/lessons/{id}/cancel

Roda com:
  docker exec mydojo_backend python -m unittest tests.integration.test_schedule_integration -v
"""

import unittest
from datetime import datetime, timedelta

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


def _lesson_payload(teacher_id: int, student_id: int, offset_hours: int = 2) -> dict:
    start = datetime.utcnow() + timedelta(hours=offset_hours)
    return {
        "teacher_id": teacher_id,
        "student_id": student_id,
        "scheduled_at": start.isoformat(),
        "duration_minutes": 60,
    }


class TestLessonCRUD(unittest.TestCase):
    """POST/GET/PATCH /api/v1/schedule/lessons/"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            owner = seed_user(s, tenant.id, role=UserRole.OWNER, email="owner@t.com")
            teacher = seed_user(s, tenant.id, role=UserRole.TEACHER, email="teacher@t.com")
            student = seed_student(s, tenant.id)
            self.tenant_id = tenant.id
            self.owner_id = owner.id
            self.teacher_id = teacher.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_list_requires_auth(self):
        resp = self.client.get(
            "/api/v1/schedule/lessons/",
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)

    def test_create_lesson_success(self):
        headers = auth_headers(self.owner_id, self.tenant_id)
        resp = self.client.post(
            "/api/v1/schedule/lessons/",
            json=_lesson_payload(self.teacher_id, self.student_id),
            headers=headers,
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()["lessons"][0]
        self.assertEqual(body["teacher_id"], self.teacher_id)
        self.assertEqual(body["student_id"], self.student_id)
        self.assertEqual(body["status"], "scheduled")

    def test_create_lesson_tenant_isolation(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            other_user = seed_user(s, other.id, email="o@outro.com")
            other_teacher = seed_user(s, other.id, role=UserRole.TEACHER, email="prof@outro.com")
            other_student = seed_student(s, other.id, email="aluno@outro.com")
            other_user_id = other_user.id
            other_teacher_id = other_teacher.id
            other_student_id = other_student.id
            other_tenant_id = other.id
        headers = auth_headers(self.owner_id, self.tenant_id)
        resp = self.client.get("/api/v1/schedule/lessons/", headers=headers)
        self.assertEqual(resp.status_code, 200)
        # Não deve ver aulas do outro tenant
        lesson_ids = [l["id"] for l in resp.json()["items"]]
        self.assertEqual(len(lesson_ids), 0)

    def test_get_lesson_success(self):
        headers = auth_headers(self.owner_id, self.tenant_id)
        create_resp = self.client.post(
            "/api/v1/schedule/lessons/",
            json=_lesson_payload(self.teacher_id, self.student_id),
            headers=headers,
        )
        lesson_id = create_resp.json()["lessons"][0]["id"]
        get_resp = self.client.get(f"/api/v1/schedule/lessons/{lesson_id}", headers=headers)
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.json()["id"], lesson_id)

    def test_get_lesson_cross_tenant_denied(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            other_owner = seed_user(s, other.id, email="o@outro.com")
            other_teacher = seed_user(s, other.id, role=UserRole.TEACHER, email="t@outro.com")
            other_student = seed_student(s, other.id, email="a@outro.com")
            other_owner_id = other_owner.id
            other_teacher_id = other_teacher.id
            other_student_id = other_student.id
            other_tenant_id = other.id
        other_headers = auth_headers(other_owner_id, other_tenant_id)
        patch_tenant(self, _fake_tenant(other_tenant_id, "outro"))
        create_resp = self.client.post(
            "/api/v1/schedule/lessons/",
            json=_lesson_payload(other_teacher_id, other_student_id),
            headers=other_headers,
        )
        other_lesson_id = create_resp.json()["lessons"][0]["id"]
        # Agora volta ao tenant principal e tenta acessar a aula do outro tenant
        patch_tenant(self, _fake_tenant(self.tenant_id))
        my_headers = auth_headers(self.owner_id, self.tenant_id)
        resp = self.client.get(f"/api/v1/schedule/lessons/{other_lesson_id}", headers=my_headers)
        self.assertEqual(resp.status_code, 404)

    def _create_past_lesson(self, headers):
        """Cria uma aula no passado (necessário para poder completar)."""
        past = datetime.utcnow() - timedelta(hours=1)
        payload = {
            "teacher_id": self.teacher_id,
            "student_id": self.student_id,
            "scheduled_at": past.isoformat(),
            "duration_minutes": 60,
        }
        return self.client.post("/api/v1/schedule/lessons/", json=payload, headers=headers)

    def test_complete_lesson(self):
        owner_headers = auth_headers(self.owner_id, self.tenant_id)
        teacher_headers = auth_headers(self.teacher_id, self.tenant_id, role="teacher")
        create_resp = self._create_past_lesson(owner_headers)
        self.assertEqual(create_resp.status_code, 201)
        lesson_id = create_resp.json()["lessons"][0]["id"]
        resp = self.client.post(
            f"/api/v1/schedule/lessons/{lesson_id}/complete",
            json={},
            headers=teacher_headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "completed")

    def test_cancel_lesson(self):
        teacher_headers = auth_headers(self.teacher_id, self.tenant_id, role="teacher")
        create_resp = self.client.post(
            "/api/v1/schedule/lessons/",
            json=_lesson_payload(self.teacher_id, self.student_id),
            headers=auth_headers(self.owner_id, self.tenant_id),
        )
        lesson_id = create_resp.json()["lessons"][0]["id"]
        resp = self.client.post(
            f"/api/v1/schedule/lessons/{lesson_id}/cancel",
            json={},
            headers=teacher_headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "cancelled")

    def test_update_scheduled_lesson(self):
        headers = auth_headers(self.owner_id, self.tenant_id)
        # Âncora determinística: amanhã ~meio-dia SP (15h UTC). Horário relativo a
        # "agora" ficava flaky — perto da meia-noite SP a aula cruzava o dia e o gate
        # de disponibilidade a rejeitava (_slot_covers não cobre aula que vira o dia).
        base = (datetime.utcnow() + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0)
        create_resp = self.client.post(
            "/api/v1/schedule/lessons/",
            json={
                "teacher_id": self.teacher_id,
                "student_id": self.student_id,
                "scheduled_at": base.isoformat(),
                "duration_minutes": 60,
            },
            headers=headers,
        )
        lesson_id = create_resp.json()["lessons"][0]["id"]
        new_time = base.replace(hour=17).isoformat()  # mesmo dia, 14h SP — seguro
        resp = self.client.patch(
            f"/api/v1/schedule/lessons/{lesson_id}",
            json={"scheduled_at": new_time},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 200)

    def test_update_completed_lesson_rejected(self):
        owner_headers = auth_headers(self.owner_id, self.tenant_id)
        teacher_headers = auth_headers(self.teacher_id, self.tenant_id, role="teacher")
        create_resp = self._create_past_lesson(owner_headers)
        lesson_id = create_resp.json()["lessons"][0]["id"]
        self.client.post(f"/api/v1/schedule/lessons/{lesson_id}/complete", json={}, headers=teacher_headers)
        new_time = (datetime.utcnow() + timedelta(hours=5)).isoformat()
        resp = self.client.patch(
            f"/api/v1/schedule/lessons/{lesson_id}",
            json={"scheduled_at": new_time},
            headers=owner_headers,
        )
        self.assertIn(resp.status_code, [400, 409, 422])


if __name__ == "__main__":
    unittest.main()
