"""
Schemas das ferramentas grátis do site (captura de e-mail).

`PoliticaIn` espelha `PoliticaInput` de
frontend/src/lib/util/politica-cancelamento.ts (mesmos nomes, em camelCase, para
o front mandar o objeto como está). Só aceita as opções que existem no
formulário: o e-mail é montado no servidor a partir delas, nunca a partir de
texto vindo do navegador. Os quatro campos livres (nomes, horário e férias) têm
tamanho limitado e não aceitam links nem e-mails, para que o formulário não
sirva para mandar spam a terceiros em nome do Bazarof.
"""
import re
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator
from pydantic_core import PydanticCustomError

from app.core.email_validation import external_email_field
from app.schemas._datetime import fmt_utc_z

# Esquema, "www.", @ ou algo com cara de domínio (palavra.tld conhecido).
_LINKISH = re.compile(
    r"(https?:|www\.|@|\b[\w-]+\.(?:com|net|org|br|io|xyz|ru|info|me|co|ly|link|app|site|"
    r"online|shop|top|biz|cc|tk|gl|gg|to|club|store|live|click|pro|vip|win)\b)",
    re.IGNORECASE,
)
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _texto_livre(v: Optional[str]) -> str:
    v = _CONTROL.sub(" ", v or "").strip()
    if _LINKISH.search(v):
        raise PydanticCustomError("free_text_link", "Este campo não aceita links nem endereços de e-mail.")
    return v


class PoliticaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    professor: str = Field("", max_length=80)
    aluno: str = Field("", max_length=80)
    horario: str = Field("", max_length=120)
    modalidade: Literal["pacote", "avulsa"]
    antecedencia: Literal["6", "12", "24", "48"]
    limite: Literal["1", "2", "3", "1a4"]
    canais: list[Literal["whatsapp", "email", "portal", "telefone"]] = Field(default_factory=list, max_length=4)
    foraPrazo: Literal["aula_dada", "reposicao", "parcial"]
    # number input vazio chega como null; gerar_politica aplica o padrão.
    parcialPct: Optional[float] = None
    prazo: Literal["7", "15", "30", "60"]
    acumula: bool
    tolerancia: bool
    toleranciaMin: Optional[float] = None
    feriados: Literal["incluidas", "repostas", "nao_cobradas"]
    ferias: str = Field("", max_length=60)
    feriasRegra: Literal["sem_cobranca", "mantida"]
    excecoes: bool
    vigencia: str = Field("", max_length=10)

    @field_validator("professor", "aluno", "horario", "ferias", mode="before")
    @classmethod
    def livre_ok(cls, v):
        return _texto_livre(v)

    @field_validator("canais")
    @classmethod
    def canais_sem_repetir(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @field_validator("vigencia")
    @classmethod
    def vigencia_ok(cls, v: str) -> str:
        v = (v or "").strip()
        if v:
            try:
                date.fromisoformat(v)
            except ValueError as exc:
                raise PydanticCustomError("date_invalid", "Data inválida.") from exc
        return v


class PoliticaEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., max_length=254)
    marketing_opt_in: bool = False
    # Honeypot: campo escondido no formulário. Gente não preenche; robô sim.
    website: str = Field("", max_length=200)
    politica: PoliticaIn

    @field_validator("email")
    @classmethod
    def email_ok(cls, v: str) -> str:
        return external_email_field(v)


class CalculoIn(BaseModel):
    """Espelha o estado da calculadora (routes/(public)/ferramentas/calculadora-preco-aula).
    Só números e opções fixas; campo vazio no navegador chega como null."""

    model_config = ConfigDict(extra="forbid")

    modo: Literal["cobrar", "ganhar"]
    cobranca: Literal["hora", "mensalidade"] = "hora"
    rendaDesejada: Optional[float] = None
    custosMensais: Optional[float] = None
    horasSemana: Optional[float] = None
    semanasFerias: Optional[float] = None
    faltasPct: Optional[float] = None
    impostoPct: Optional[float] = None
    precoHoraInformado: Optional[float] = None
    mensalidadeInformada: Optional[float] = None
    aulasSemanaPlano: Optional[float] = None


class CalculoEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., max_length=254)
    marketing_opt_in: bool = False
    website: str = Field("", max_length=200)  # honeypot
    calculo: CalculoIn

    @field_validator("email")
    @classmethod
    def email_ok(cls, v: str) -> str:
        return external_email_field(v)


class ToolLeadAdmin(BaseModel):
    id: int
    email: str
    tool: str
    marketing_opt_in: bool
    opt_in_at: Optional[datetime] = None
    unsubscribed_at: Optional[datetime] = None
    request_count: int
    last_sent_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @field_serializer("opt_in_at", "unsubscribed_at", "last_sent_at", "created_at", "updated_at")
    def _dt(self, v: Optional[datetime]) -> Optional[str]:
        return fmt_utc_z(v)

