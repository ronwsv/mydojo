from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint


class GraduationRank(SQLModel, table=True):
    """
    Um degrau da escada de graduação de uma modalidade, configurável por escola.
    Ex.: BJJ → Branca, Azul, Roxa, Marrom, Preta; Judô → 6º Kyu … 1º Dan.
    O plano é explícito: não impor sequência universal — cada escola configura a
    sua, respeitando linhagem/federação. modality guarda o .value de Modality como
    texto (validado no schema), mesmo precedente de Certificate.belt / GroupClass.
    """

    __tablename__ = "graduation_ranks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "modality", "order", name="uq_rank_tenant_modality_order"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    modality: str                                   # valor de Modality (ex.: "jiu_jitsu")
    name: str                                       # "Faixa Azul", "5º Kyu"
    order: int                                      # posição na escada (0 = primeira)
    max_degrees: int = Field(default=0)             # graus dentro da faixa (0 = sem graus)

    # Requisitos QUANTITATIVOS para atingir este rank (opcionais; a escola define).
    # Cumpri-los NÃO promove automaticamente — a aprovação do mestre é sempre final.
    min_classes: Optional[int] = None               # presenças mínimas
    min_months: Optional[int] = None                # tempo mínimo no rank anterior

    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Graduation(SQLModel, table=True):
    """
    Registro histórico: um aluno atingiu um rank (faixa/grau) numa data, com aprovação
    do mestre. Timeline de promoções — substitui o lossy Student.belt_updated_at.
    Snapshot de rank_name/rank_order: editar ou remover um GraduationRank depois não
    corrompe o histórico já registrado.
    """

    __tablename__ = "graduations"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)

    modality: str                                   # valor de Modality
    rank_name: str                                  # snapshot do nome do rank
    rank_order: int                                 # snapshot da posição na escada
    degree: int = Field(default=0)                  # grau dentro da faixa

    graduated_on: date
    approved_by: int = Field(foreign_key="users.id")   # o mestre que aprovou
    notes: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
