import uuid
from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class Certificate(SQLModel, table=True):
    """
    Certificado de conclusão emitido pela escola para um aluno.
    Gerado manualmente a critério do professor/dono da escola.
    O PDF é salvo em /app/uploads/certificates/{tenant_id}/{id}.pdf.
    """

    __tablename__ = "certificates"

    id: Optional[int] = Field(default=None, primary_key=True)

    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    created_by: int = Field(foreign_key="users.id")

    # Snapshot dos dados no momento da emissão (editáveis antes de gerar)
    student_name: str
    course_name: str       # ex: "Inglês"
    level: str             # ex: "B1"
    issued_by: str         # professor ou razao_social da escola

    course_start: date
    course_end: date
    issued_at: date

    # Token público para download sem autenticação (link enviado por WhatsApp/email)
    share_token: str = Field(default_factory=lambda: uuid.uuid4().hex, unique=True, index=True)

    created_at: datetime = Field(default_factory=datetime.utcnow)
