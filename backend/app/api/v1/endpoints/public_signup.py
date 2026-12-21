"""
Auto Cadastro público — alunos se cadastram via link compartilhado pelo professor.
Não requer autenticação. Token identifica o tenant de forma opaca.
"""
import secrets
from datetime import date as _date
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlmodel import select

from app.api.deps import OwnerOrAdmin, SessionDep
from app.core.email_validation import ensure_email_domain_accepts_mail, external_email_field
from app.core.rate_limit import limiter
from app.models.student import Language, LanguageLevel, Student, StudentStatus
from app.models.site import SiteContent
from app.models.tenant import Tenant

router = APIRouter()

# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class SignupInfoResponse(BaseModel):
    """Dados públicos da escola exibidos no formulário de auto cadastro."""
    school_name: str
    logo_url: Optional[str] = None
    tagline: Optional[str] = None
    languages: list[str] = []


class StudentSignupRequest(BaseModel):
    """Dados preenchidos pelo aluno no formulário público.

    Antes: só nome + telefone obrigatórios — resultava em aluno sem CPF,
    sem e-mail e sem endereço, quebrando emissão de cobrança no Asaas.
    Agora exige TODOS os campos necessários pra criar customer Asaas e
    emitir boleto/PIX, alinhado com o wizard de Nova Matrícula do painel.
    """
    full_name: str
    email: str = Field(..., max_length=254)       # obrigatório (app/core/email_validation.py)
    phone: str
    birth_date: Optional[str] = None              # "YYYY-MM-DD" ou None
    cpf: str                                      # obrigatório (DV)

    # Endereço — necessário pro Asaas emitir boleto.
    address_zip: str
    address_street: str
    address_number: str
    address_neighborhood: str
    address_complement: Optional[str] = None      # único endereço opcional
    address_city: str
    address_state: str

    language: Language = Language.ENGLISH
    level: LanguageLevel = LanguageLevel.A1
    message: Optional[str] = None                 # campo livre "Como posso te ajudar?"

    @field_validator("full_name")
    @classmethod
    def name_ok(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v

    @field_validator("phone")
    @classmethod
    def phone_ok(cls, v: str) -> str:
        digits = "".join(c for c in v if c.isdigit())
        if len(digits) < 8:
            raise ValueError("Telefone inválido.")
        return v

    @field_validator("email")
    @classmethod
    def email_ok(cls, v: str) -> str:
        # Sintaxe + domínio descartável (sem rede); o DNS é checado no endpoint.
        return external_email_field(v)

    @field_validator("cpf")
    @classmethod
    def cpf_ok(cls, v: str) -> str:
        # DV obrigatório: blinda contra "00000000000" e typo trivial. Asaas
        # rejeita CPF inválido na hora de criar customer; melhor pegar aqui.
        from app.schemas.students import _validate_cpf_strict
        return _validate_cpf_strict(v)

    @field_validator("address_zip")
    @classmethod
    def zip_ok(cls, v: str) -> str:
        digits = "".join(c for c in v if c.isdigit())
        if len(digits) != 8:
            raise ValueError("CEP deve ter 8 dígitos.")
        return digits

    @field_validator("address_state")
    @classmethod
    def state_ok(cls, v: str) -> str:
        v = v.strip().upper()
        if len(v) != 2:
            raise ValueError("UF deve ter 2 letras.")
        return v

    @field_validator("address_street", "address_number", "address_neighborhood", "address_city")
    @classmethod
    def address_field_ok(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("Campo de endereço obrigatório.")
        return v


class StudentSignupResponse(BaseModel):
    message: str
    student_id: int


class SignupTokenResponse(BaseModel):
    token: str
    signup_url: str
    enabled: bool


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_tenant_by_token(token: str, session) -> Tenant:
    tenant = session.exec(
        select(Tenant).where(Tenant.signup_token == token, Tenant.is_active == True)
    ).first()
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link de cadastro inválido ou expirado.",
        )
    if not tenant.signup_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="O cadastro de novos alunos está temporariamente desativado.",
        )
    return tenant


# ---------------------------------------------------------------------------
# GET /public/signup/{token} — info pública da escola
# ---------------------------------------------------------------------------

@router.get("/signup/{token}", response_model=SignupInfoResponse)
def get_signup_info(token: str, session: SessionDep):
    """Retorna os dados públicos da escola para exibir no formulário."""
    tenant = _get_tenant_by_token(token, session)

    site = session.exec(
        select(SiteContent).where(SiteContent.tenant_id == tenant.id)
    ).first()

    school_name = (site and site.display_name) or tenant.name

    # Extrai lista de idiomas a partir do texto livre do site (bio).
    # SiteContent não tem campo "about_text" nem "tagline" — usa bio + title.
    languages: list[str] = []
    if site and site.bio:
        mapping = {
            "inglês": "Inglês", "ingles": "Inglês",
            "espanhol": "Espanhol",
            "francês": "Francês", "frances": "Francês",
            "alemão": "Alemão", "alemao": "Alemão",
            "italiano": "Italiano",
            "português": "Português", "portugues": "Português",
        }
        text_lower = site.bio.lower()
        languages = [v for k, v in mapping.items() if k in text_lower]

    return SignupInfoResponse(
        school_name=school_name,
        logo_url=site.photo_url if site else tenant.logo_url,
        tagline=site.title if site else None,
        languages=languages or ["Inglês"],
    )


# ---------------------------------------------------------------------------
# POST /public/signup/{token} — cadastro do aluno
# ---------------------------------------------------------------------------

@router.post(
    "/signup/{token}",
    response_model=StudentSignupResponse,
    status_code=status.HTTP_201_CREATED,
)
# Pilar 11 do checklist: cadastro público sem limite específico — cada request
# cria linha no banco. 5/h por IP acomoda irmãos/família no mesmo IP e mata
# cadastro em massa.
@limiter.limit("5/hour")
def student_signup(request: Request, token: str, payload: StudentSignupRequest, session: SessionDep):
    """
    Cria um aluno com status INACTIVE (aguardando ativação pelo professor).
    Sem senha — não acessa o portal até o professor ativar o acesso.
    """
    tenant = _get_tenant_by_token(token, session)

    # Domínio do e-mail precisa existir e receber e-mail (sintaxe e descartáveis
    # já foram barrados no schema).
    ensure_email_domain_accepts_mail(payload.email, "email")

    # Verifica duplicata de e-mail dentro do tenant
    if payload.email:
        existing = session.exec(
            select(Student).where(
                Student.tenant_id == tenant.id,
                Student.email == payload.email,
                Student.is_active == True,
            )
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Já existe um aluno cadastrado com este e-mail.",
            )

    # birth_date: converte string → date
    birth_date = None
    if payload.birth_date:
        try:
            birth_date = _date.fromisoformat(payload.birth_date)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Data de nascimento inválida. Use o formato AAAA-MM-DD.",
            )

    # Usa a mensagem como nota pedagógica inicial
    notes = payload.message.strip() if payload.message else None

    student = Student(
        tenant_id=tenant.id,
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        birth_date=birth_date,
        cpf=payload.cpf,
        # Endereço completo — necessário pro Asaas emitir boleto.
        address_zip=payload.address_zip,
        address_street=payload.address_street,
        address_number=payload.address_number,
        address_neighborhood=payload.address_neighborhood,
        address_complement=payload.address_complement,
        address_city=payload.address_city,
        address_state=payload.address_state,
        language=payload.language,
        level=payload.level,
        pedagogical_notes=notes,
        status=StudentStatus.INACTIVE,   # aguarda ativação pelo professor
        is_active=True,
    )
    session.add(student)
    session.commit()
    session.refresh(student)

    return StudentSignupResponse(
        message=(
            f"Cadastro realizado com sucesso! "
            f"{tenant.name} entrará em contato em breve."
        ),
        student_id=student.id,
    )


# ---------------------------------------------------------------------------
# GET /tenants/signup-token — obtém (ou gera) o token da escola
# ---------------------------------------------------------------------------

@router.get("/tenants/signup-token", response_model=SignupTokenResponse)
def get_signup_token(
    session: SessionDep,
    current_user: OwnerOrAdmin,
):
    """Retorna o token de signup do tenant. Gera um novo se não existir."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    if not tenant.signup_token:
        tenant.signup_token = secrets.token_urlsafe(24)
        session.add(tenant)
        session.commit()
        session.refresh(tenant)

    base_url = "https://bazarof.com.br"
    signup_url = f"{base_url}/auto-cadastro?t={tenant.signup_token}"

    return SignupTokenResponse(
        token=tenant.signup_token,
        signup_url=signup_url,
        enabled=tenant.signup_enabled,
    )


# ---------------------------------------------------------------------------
# PATCH /tenants/signup-token/toggle — ativa/desativa cadastro público
# ---------------------------------------------------------------------------

@router.patch("/tenants/signup-token/toggle", response_model=SignupTokenResponse)
def toggle_signup(
    session: SessionDep,
    current_user: OwnerOrAdmin,
):
    """Ativa ou desativa o formulário público de auto cadastro."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    if not tenant.signup_token:
        tenant.signup_token = secrets.token_urlsafe(24)

    tenant.signup_enabled = not tenant.signup_enabled
    session.add(tenant)
    session.commit()
    session.refresh(tenant)

    base_url = "https://bazarof.com.br"
    signup_url = f"{base_url}/auto-cadastro?t={tenant.signup_token}"

    return SignupTokenResponse(
        token=tenant.signup_token,
        signup_url=signup_url,
        enabled=tenant.signup_enabled,
    )


# ---------------------------------------------------------------------------
# POST /tenants/signup-token/regenerate — gera novo token (invalida o anterior)
# ---------------------------------------------------------------------------

@router.post("/tenants/signup-token/regenerate", response_model=SignupTokenResponse)
def regenerate_signup_token(
    session: SessionDep,
    current_user: OwnerOrAdmin,
):
    """Gera um novo token, invalidando o link anterior."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    tenant.signup_token = secrets.token_urlsafe(24)
    session.add(tenant)
    session.commit()
    session.refresh(tenant)

    base_url = "https://bazarof.com.br"
    signup_url = f"{base_url}/auto-cadastro?t={tenant.signup_token}"

    return SignupTokenResponse(
        token=tenant.signup_token,
        signup_url=signup_url,
        enabled=tenant.signup_enabled,
    )
