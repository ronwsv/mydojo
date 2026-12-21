"""
Geração de PDF de contrato usando fpdf2.
Segue o modelo completo E2L: CONTRATO DE PRESTAÇÃO DE SERVIÇOS EDUCACIONAIS
(27 cláusulas + Anexo I — Ficha de Contratação).

O PDF gerado aqui é o documento que o aluno assina no DocuSeal: o serviço
docuseal.py clona o template base, SUBSTITUI o PDF pelo arquivo gerado nesta
função e posiciona os campos de assinatura/CPF a partir do sidecar
`{contract_id}.json` gravado ao final. Por isso o bloco de captura de
coordenadas (sig_area / cpf_area) NÃO pode ser alterado no formato.
"""
import math
from datetime import date
from pathlib import Path
from typing import Optional

from fpdf import FPDF

_UPLOADS_DIR = Path("/app/uploads")

# Cores da marca
_DARK_BLUE = (30, 58, 95)
_ORANGE    = (240, 123, 48)
_GRAY_TEXT = (60, 60, 60)
_LIGHT_BG  = (245, 247, 250)

# Mapeamento de caracteres fora do latin-1 para equivalentes seguros
_LATIN1_FIXES = str.maketrans({
    "–": "-",   # en dash → hífen
    "—": "-",   # em dash → hífen
    "‘": "'",   # aspas esquerda
    "’": "'",   # aspas direita
    "“": '"',   # aspas dupla esquerda
    "”": '"',   # aspas dupla direita
    "…": "...", # reticências
    " ": " ",   # non-breaking space
})


def _safe(text: str) -> str:
    """Converte chars fora do latin-1 para equivalentes seguros para fpdf2 core fonts."""
    return text.translate(_LATIN1_FIXES)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fmt_currency(v: Optional[float]) -> str:
    if v is None:
        return "—"
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def _fmt_date(d: Optional[date]) -> str:
    if d is None:
        return "Indeterminado"
    return d.strftime("%d/%m/%Y")


def _months_between(start: date, end: Optional[date]) -> Optional[int]:
    if end is None:
        return None
    months = (end.year - start.year) * 12 + (end.month - start.month)
    return max(1, months)


def _months_label(n: Optional[int]) -> str:
    if n is None:
        return "Indeterminado"
    labels = {
        1: "UM", 2: "DOIS", 3: "TRÊS", 4: "QUATRO", 5: "CINCO",
        6: "SEIS", 7: "SETE", 8: "OITO", 9: "NOVE", 10: "DEZ",
        11: "ONZE", 12: "DOZE",
    }
    word = labels.get(n, str(n).upper())
    return f"{n} ({word})"


def _day_label(n: Optional[int]) -> str:
    if n is None:
        return "—"
    labels = {
        1:"UM", 2:"DOIS", 3:"TRÊS", 4:"QUATRO", 5:"CINCO", 6:"SEIS",
        7:"SETE", 8:"OITO", 9:"NOVE", 10:"DEZ", 11:"ONZE", 12:"DOZE",
        13:"TREZE", 14:"QUATORZE", 15:"QUINZE", 16:"DEZESSEIS",
        17:"DEZESSETE", 18:"DEZOITO", 19:"DEZENOVE", 20:"VINTE",
        21:"VINTE E UM", 25:"VINTE E CINCO", 28:"VINTE E OITO",
        30:"TRINTA",
    }
    word = labels.get(n, str(n).upper())
    return f"{n} ({word})"


def _pct_label(v: Optional[float], default: float) -> str:
    """Percentual sem casas decimais desnecessárias (2.0 → '2')."""
    val = v if v is not None else default
    return f"{val:.0f}"


_UNIDADES = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete",
             "oito", "nove", "dez", "onze", "doze", "treze", "quatorze", "quinze",
             "dezesseis", "dezessete", "dezoito", "dezenove"]
_DEZENAS = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta",
            "setenta", "oitenta", "noventa"]


def _extenso(n: Optional[int]) -> str:
    """Número por extenso em minúsculas para 0-99 (dias/meses do contrato)."""
    if n is None:
        return "____"
    if n < 20:
        return _UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DEZENAS[d] if u == 0 else f"{_DEZENAS[d]} e {_UNIDADES[u]}"
    return str(n)


def _modality_flags(modality: Optional[str]) -> dict:
    """Marca a checkbox correspondente à modalidade contratada (Cláusula 2ª)."""
    m = (modality or "").lower()
    flags = {"vip1": False, "vip2": False, "duo": False, "small": False, "corp": False}
    if any(k in m for k in ("corp", "in-company", "in company", "empresa")):
        flags["corp"] = True
    elif any(k in m for k in ("dupla", "duo")):
        flags["duo"] = True
    elif any(k in m for k in ("small", "grupo", "group")):
        flags["small"] = True
    elif "2" in m:
        flags["vip2"] = True
    else:
        flags["vip1"] = True
    return flags


# ---------------------------------------------------------------------------
# PDF class
# ---------------------------------------------------------------------------

class ContractPDF(FPDF):
    def __init__(self, school_display: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.school_display = school_display
        self.set_auto_page_break(auto=True, margin=22)
        self.set_margins(left=22, top=18, right=22)
        self.add_page()

    def header(self):
        # Barra superior colorida
        self.set_fill_color(*_DARK_BLUE)
        self.rect(0, 0, 210, 6, "F")
        self.ln(8)

    def footer(self):
        self.set_y(-14)
        self.set_draw_color(*_DARK_BLUE)
        self.set_line_width(0.3)
        self.line(22, self.get_y(), 188, self.get_y())
        self.ln(2)
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(140, 140, 140)
        self.cell(0, 5, _safe(f"{self.school_display}  -  Pagina {self.page_no()}"), align="C")

    # ── Títulos de cláusula ──────────────────────────────────────────────────
    def clause_title(self, text: str):
        self.ln(4)
        self.set_font("Helvetica", "B", 9.5)
        self.set_text_color(*_DARK_BLUE)
        self.multi_cell(0, 6, _safe(text), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*_GRAY_TEXT)

    # ── Parágrafo de cláusula ────────────────────────────────────────────────
    def clause_body(self, text: str):
        self.set_font("Helvetica", "", 9)
        self.set_text_color(*_GRAY_TEXT)
        self.multi_cell(0, 5.2, _safe(text), align="J")
        self.ln(0.5)

    # ── Linha de campo (Label: Valor) ────────────────────────────────────────
    def field_row(self, label: str, value: str, label_w: float = 52):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(90, 90, 90)
        self.cell(label_w, 5.5, _safe(label), new_x="RIGHT", new_y="TOP")
        self.set_font("Helvetica", "", 9)
        self.set_text_color(20, 20, 20)
        self.multi_cell(0, 5.5, _safe(value), new_x="LMARGIN", new_y="NEXT")

    # ── Checkbox ─────────────────────────────────────────────────────────────
    def checkbox_row(self, checked: bool, text: str):
        mark = "X" if checked else " "
        self.set_font("Helvetica", "", 9)
        self.set_text_color(*_GRAY_TEXT)
        self.multi_cell(0, 5.5, _safe(f"( {mark} )  {text}"), new_x="LMARGIN", new_y="NEXT")

    # ── Bloco de seção com fundo ─────────────────────────────────────────────
    def section_header(self, text: str):
        self.ln(5)
        self.set_fill_color(*_LIGHT_BG)
        self.set_draw_color(*_DARK_BLUE)
        self.set_line_width(0.4)
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(*_DARK_BLUE)
        self.cell(0, 7, _safe(f"  {text}"), border="L", fill=True, new_x="LMARGIN", new_y="NEXT")
        self.ln(3)
        self.set_text_color(*_GRAY_TEXT)

    # ── Subtítulo simples (ex: CONTRATADA / CONTRATANTE) ─────────────────────
    def sub_header(self, text: str):
        self.ln(2)
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(*_ORANGE)
        self.cell(0, 5.5, _safe(text), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*_GRAY_TEXT)

    # ── Linha do Anexo (label + valor ou linha em branco) ────────────────────
    def anexo_row(self, label: str, value: Optional[str]):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(90, 90, 90)
        self.cell(48, 6, _safe(label), new_x="RIGHT", new_y="TOP")
        self.set_font("Helvetica", "", 9)
        self.set_text_color(20, 20, 20)
        shown = value if (value not in (None, "", "—")) else "_" * 45
        self.multi_cell(0, 6, _safe(str(shown)), new_x="LMARGIN", new_y="NEXT")
        self.ln(0.5)


# ---------------------------------------------------------------------------
# Função pública
# ---------------------------------------------------------------------------

# TODO(jurídico): texto herdado do contrato de idiomas; revisar com advogado para artes marciais
# (termo de responsabilidade, riscos da prática, atestado médico, responsável legal de menores).
def generate_contract_pdf(
    *,
    # Identificação
    contract_id: int,
    tenant_id: int,
    title: str,

    # CONTRATADA (escola)
    school_name: str,           # razao_social ou name
    school_cnpj: Optional[str],
    school_phone: Optional[str],
    school_email: Optional[str],
    school_city: Optional[str],
    school_state: Optional[str],

    # CONTRATANTE (aluno)
    student_name: str,
    student_email: Optional[str],
    student_phone: Optional[str],
    student_cpf: Optional[str],
    student_rg: Optional[str] = None,
    student_address: Optional[str] = None,
    student_responsible_name: Optional[str] = None,
    student_responsible_cpf: Optional[str] = None,

    # Contrato
    service_description: str,   # ex: "Inglês e Espanhol Corporativo"
    modality: str,              # label da modalidade (ex: "VIP – 1 aula semanal")
    session_duration_minutes: int,
    format_online: bool,
    teacher_name: Optional[str] = None,
    class_platform: Optional[str] = None,
    class_weekday: Optional[str] = None,
    class_time: Optional[str] = None,
    preferred_schedule: Optional[str] = None,
    weekly_frequency: Optional[int] = None,

    # Vigência
    valid_from: date,
    valid_until: Optional[date],

    # Financeiro
    monthly_value: Optional[float],
    billing_day: Optional[int],
    punctuality_discount_percent: Optional[float],
    interest_rate: Optional[float],   # % ao mês
    fine_rate: Optional[float],       # % multa

    # Rescisão
    notice_days: int,
    cancellation_fee_percent: float,

    # Foro e extras
    jurisdiction_city: Optional[str],
    notes: Optional[str],
    generated_on: date,
) -> str:
    """
    Gera o PDF do contrato completo E2L e o salva em
    /uploads/contracts/{tenant_id}/{contract_id}.pdf. Retorna o caminho relativo.
    Grava também o sidecar {contract_id}.json com as áreas dos campos de
    assinatura/CPF do CONTRATANTE (consumido por docuseal.py).
    """
    dest_dir = _UPLOADS_DIR / "contracts" / str(tenant_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    filepath = dest_dir / f"{contract_id}.pdf"

    n_months = _months_between(valid_from, valid_until)
    school_display = school_name
    foro_city = jurisdiction_city or school_city or "São Paulo"
    foro_state = school_state or "SP"

    interest = _pct_label(interest_rate, 1.0)
    fine = _pct_label(fine_rate, 2.0)
    fee = _pct_label(cancellation_fee_percent, 30.0)
    flags = _modality_flags(modality)

    formato_str = "online e ao vivo" if format_online else "presencial"
    plataforma = class_platform or ("Google Meet, Zoom, Microsoft Teams ou similar" if format_online else "—")
    horario_reservado = None
    if class_weekday or class_time:
        horario_reservado = " ".join(p for p in (class_weekday, ("às " + class_time) if class_time else None) if p)
    elif preferred_schedule:
        horario_reservado = preferred_schedule

    pdf = ContractPDF(school_display=school_display)

    # ── TÍTULO ────────────────────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(*_DARK_BLUE)
    pdf.cell(0, 7, "CONTRATO DE PRESTACAO DE SERVICOS EDUCACIONAIS", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(110, 110, 110)
    pdf.cell(0, 5, "ENSINO DE ARTES MARCIAIS", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(*_ORANGE)
    pdf.cell(0, 6, _safe(service_description.upper()), align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)
    pdf.set_draw_color(*_DARK_BLUE)
    pdf.set_line_width(0.5)
    pdf.line(22, pdf.get_y(), 188, pdf.get_y())
    pdf.ln(4)

    # ── IDENTIFICAÇÃO DAS PARTES ──────────────────────────────────────────────
    pdf.section_header("IDENTIFICACAO DAS PARTES")

    pdf.sub_header("CONTRATADA")
    pdf.field_row("Razão social:", school_name)
    if school_cnpj:
        pdf.field_row("CNPJ/MEI:", school_cnpj)
    sede = " - ".join(p for p in (school_city, school_state) if p)
    if sede:
        pdf.field_row("Sede:", sede)
    if school_email:
        pdf.field_row("E-mail:", school_email)
    if school_phone:
        pdf.field_row("WhatsApp:", school_phone)

    pdf.sub_header("CONTRATANTE")
    pdf.field_row("Nome / Razão social:", student_name)
    pdf.field_row("CPF / CNPJ:", student_cpf or "____________________")
    pdf.field_row("RG:", student_rg or "____________________")
    if student_address:
        pdf.field_row("Endereço:", student_address)
    if student_email:
        pdf.field_row("E-mail:", student_email)
    if student_phone:
        pdf.field_row("WhatsApp:", student_phone)
    if student_responsible_name:
        rep = student_responsible_name
        if student_responsible_cpf:
            rep += f"  —  CPF: {student_responsible_cpf}"
        pdf.field_row("Representante legal:", rep)

    pdf.ln(3)
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.set_text_color(*_GRAY_TEXT)
    pdf.multi_cell(0, 5,
        _safe(
            'As partes acima identificadas, doravante designadas em conjunto "Partes" e '
            'isoladamente "CONTRATADA" e "CONTRATANTE", celebram o presente Contrato de '
            'Prestação de Serviços Educacionais ("Contrato"), que se regerá pelas cláusulas e '
            'condições a seguir, e, subsidiariamente, pelo Código Civil (Lei nº 10.406/2002), '
            'pelo Código de Defesa do Consumidor (Lei nº 8.078/1990, quando aplicável), pela Lei '
            'Geral de Proteção de Dados (Lei nº 13.709/2018) e pela Medida Provisória nº 2.200-2/2001.'
        ),
        align="J")

    # ── CLÁUSULA 1ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 1ª – DO OBJETO")
    pdf.clause_body(
        f"1.1. O presente Contrato tem por objeto a prestação, pela CONTRATADA, de serviços "
        f"de ensino de artes marciais – {service_description} – (\"Serviços\"), conforme a modalidade, carga horária e formato "
        "especificados na Cláusula 2ª e no Anexo de Contratação."
    )
    pdf.clause_body(
        "1.2. Os Serviços têm natureza de consultoria e coaching linguístico continuado, "
        "vocacionados ao desenvolvimento da comunicação profissional, da fluência situacional e "
        "da presença executiva do CONTRATANTE em ambientes corporativos."
    )
    pdf.clause_body(
        "1.3. A CONTRATADA obriga-se a empregar os melhores esforços profissionais, técnicos e "
        "metodológicos na prestação dos Serviços (obrigação de meio), não havendo garantia de "
        "resultado específico – tais como aprovação em exames, promoções, certificações de "
        "proficiência ou nível de fluência em prazo determinado –, uma vez que o resultado depende "
        "de fatores alheios ao controle da CONTRATADA, notadamente o empenho, a disciplina, a "
        "assiduidade, a participação ativa e a prática extraclasse do CONTRATANTE."
    )
    pdf.clause_body(
        "1.4. Este Contrato e seus eventuais Anexos, Propostas Comerciais e Fichas de Matrícula "
        "assinadas eletronicamente formam um único instrumento contratual, prevalecendo, em caso "
        "de conflito, o quanto disposto neste corpo contratual."
    )

    # ── CLÁUSULA 2ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 2ª – DA MODALIDADE, CARGA HORÁRIA E FORMATO")
    pdf.clause_body(
        f"2.1. Modalidade contratada: {modality}, com aulas de {session_duration_minutes} "
        "(sessenta) minutos, conforme assinalado:"
    )
    pdf.checkbox_row(flags["vip1"], "VIP Individual – 1 (uma) aula semanal de 60 (sessenta) minutos")
    pdf.checkbox_row(flags["vip2"], "VIP Individual – 2 (duas) aulas semanais de 60 (sessenta) minutos")
    pdf.checkbox_row(flags["duo"], "Dupla (Duo) – 1 (uma) aula semanal de 60 (sessenta) minutos")
    pdf.checkbox_row(flags["small"], "Small Group – 1 (uma) aula semanal de 60 (sessenta) minutos (4 a 6 alunos)")
    pdf.checkbox_row(flags["corp"], "Corporativo/In-Company – conforme Anexo de Treinamento Corporativo (Cláusula 18ª)")
    if format_online:
        pdf.clause_body(
            f"2.2. As aulas ocorrerão de forma online e ao vivo, por meio de plataforma digital de "
            f"videoconferência definida pela CONTRATADA ({plataforma}), salvo ajuste diverso "
            "formalizado por escrito entre as Partes."
        )
    else:
        pdf.clause_body(
            "2.2. As aulas ocorrerão de forma presencial, no local ajustado entre as Partes, salvo "
            "ajuste diverso formalizado por escrito."
        )
    pdf.clause_body(
        "2.3. A modalidade, a frequência semanal e a carga horária contratadas constituem condição "
        "essencial deste Contrato e integram diretamente a formação do preço estabelecido na "
        "Cláusula 5ª, não podendo ser alteradas unilateralmente por qualquer das Partes durante a "
        "vigência contratual, ressalvado o disposto na Cláusula 6ª (Upgrade)."
    )

    # ── CLÁUSULA 3ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 3ª – DO DIA, HORÁRIO E ALTERAÇÃO DAS AULAS")
    txt_31 = (
        "3.1. O dia da semana e o horário fixo das aulas serão definidos de comum acordo entre as "
        "Partes no início da vigência contratual e passarão a constituir o \"Horário Reservado\", "
        "nos termos da Cláusula 8ª."
    )
    if horario_reservado:
        txt_31 += f" Fica desde já estabelecido como Horário Reservado: {horario_reservado}."
    pdf.clause_body(txt_31)
    pdf.clause_body(
        "3.2. Qualquer alteração definitiva do Horário Reservado dependerá de solicitação formal por "
        "escrito (e-mail ou WhatsApp institucional), com antecedência mínima de 7 (sete) dias "
        "corridos, e estará condicionada à disponibilidade de agenda da CONTRATADA, não "
        "constituindo direito automático do CONTRATANTE."
    )
    pdf.clause_body(
        "3.3. A CONTRATADA não garante disponibilidade irrestrita de horários alternativos, "
        "especialmente em períodos de alta ocupação de agenda."
    )
    pdf.clause_body(
        "3.4. Alterações pontuais e excepcionais de uma única aula poderão ser combinadas diretamente "
        "entre as Partes, sem que isso configure alteração do Horário Reservado padrão, que permanece "
        "válido para as semanas subsequentes."
    )

    # ── CLÁUSULA 4ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 4ª – DA VIGÊNCIA")
    if n_months:
        prazo_txt = f"pelo prazo de {n_months} ({_extenso(n_months)}) meses"
    else:
        prazo_txt = "por prazo indeterminado"
    txt_41 = (
        f"4.1. O presente Contrato vigorará {prazo_txt}, com início "
        "na data da primeira aula efetivamente realizada (\"Data de Início\"), independentemente da "
        "data de assinatura."
    )
    txt_41 += f" Início previsto: {_fmt_date(valid_from)}"
    if valid_until:
        txt_41 += f"; término previsto: {_fmt_date(valid_until)}."
    else:
        txt_41 += "."
    pdf.clause_body(txt_41)
    pdf.clause_body(
        "4.2. Durante a vigência contratual, não será permitida a redução do plano, da carga horária "
        "ou da frequência semanal contratada, ressalvadas as hipóteses de suspensão temporária "
        "(Cláusula 7ª) e rescisão (Cláusula 12ª)."
    )
    pdf.clause_body(
        "4.3. Encerrado o prazo de vigência, o Contrato não se renova automaticamente. A "
        "continuidade da prestação dos Serviços dependerá de novo instrumento contratual ou de termo "
        "aditivo formal entre as Partes, sendo que a mera continuidade de fato das aulas após o termo "
        "final, sem oposição de qualquer das Partes, será regida pelas mesmas condições financeiras e "
        "operacionais deste Contrato até a formalização da renovação, sem prejuízo do direito de "
        "qualquer das Partes de não renovar."
    )

    # ── CLÁUSULA 5ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 5ª – DO VALOR E DAS CONDIÇÕES DE PAGAMENTO")
    pdf.clause_body(
        f"5.1. Pela prestação dos Serviços, o CONTRATANTE pagará à CONTRATADA o valor mensal de "
        f"{_fmt_currency(monthly_value)}, com vencimento todo dia {_day_label(billing_day)} de cada mês."
    )
    pdf.clause_body(
        "5.1-A. Para todos os efeitos deste Contrato, entende-se por \"Ciclo Mensal de Cobrança\" o "
        "período compreendido entre um vencimento mensal e o vencimento imediatamente subsequente, "
        "correspondente à unidade indivisível de reserva do Horário Reservado remunerada pela "
        "mensalidade, nos termos da Cláusula 8ª. Iniciado um Ciclo Mensal de Cobrança, este é devido "
        "em sua integralidade, independentemente do número de dias nele efetivamente utilizados pelo "
        "CONTRATANTE."
    )
    pdf.clause_body(
        "5.2. O valor mensal remunera a reserva do Horário Reservado na agenda da CONTRATADA durante "
        "o mês vigente, e não exclusivamente a quantidade isolada de aulas efetivamente ministradas, "
        "nos termos detalhados na Cláusula 8ª."
    )
    txt_53 = (
        "5.3. O valor contratado poderá considerar desconto de fidelidade e/ou de pagamento pontual, "
        "expressamente condicionado à quitação das mensalidades dentro do vencimento."
    )
    if punctuality_discount_percent:
        txt_53 += f" O desconto de pontualidade aplicável é de {_pct_label(punctuality_discount_percent, 0)}%."
    txt_53 += (
        " A ocorrência de atraso superior a 5 (cinco) dias corridos em qualquer mês importará, a "
        "partir do mês subsequente, na perda automática do referido desconto, passando a viger o "
        "valor cheio da tabela de preços da CONTRATADA, sem necessidade de aviso prévio adicional, "
        "uma vez que tal consequência já é de conhecimento prévio do CONTRATANTE por força desta "
        "cláusula."
    )
    pdf.clause_body(txt_53)
    pdf.clause_body(
        "5.4. Os valores poderão ser reajustados anualmente, a cada aniversário da Data de Início, "
        "pela variação acumulada do IPCA (IBGE) no período, ou por índice que venha a substituí-lo, "
        "mediante comunicação prévia ao CONTRATANTE com antecedência mínima de 30 (trinta) dias."
    )

    # ── CLÁUSULA 5ª-A ─────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 5ª-A – DA INADIMPLÊNCIA")
    pdf.clause_body(
        "5-A.1. O atraso no pagamento por prazo superior a 5 (cinco) dias corridos contados do "
        "vencimento implicará a suspensão automática das aulas até a regularização integral do "
        "débito, sem prejuízo da manutenção da cobrança da mensalidade vigente, uma vez que o "
        "Horário Reservado permanece indisponível a terceiros durante o período de inadimplência "
        "(Cláusula 8ª)."
    )
    pdf.clause_body(
        f"5-A.2. Sobre o valor em atraso incidirá multa moratória de {fine}% (por cento), juros de "
        f"mora de {interest}% (por cento) ao mês, calculados pro rata die, além de correção monetária "
        "pelo IPCA (ou índice substituto) a partir do vencimento."
    )
    pdf.clause_body(
        "5-A.3. Persistindo a inadimplência por mais de 15 (quinze) dias corridos, a CONTRATADA "
        "notificará formalmente o CONTRATANTE, por e-mail e/ou WhatsApp institucional, concedendo-lhe "
        "prazo adicional de 5 (cinco) dias úteis para quitação, sendo assegurado o direito de "
        "regularização antes de qualquer medida adicional prevista nesta cláusula."
    )
    pdf.clause_body(
        "5-A.4. Escoado o prazo da notificação sem a devida quitação, a CONTRATADA poderá, "
        "cumulativamente ou de forma independente: (i) proceder à inscrição do nome do CONTRATANTE em "
        "cadastros de proteção ao crédito (SPC, Serasa ou similares), nos termos da legislação "
        "vigente; (ii) rescindir o Contrato por justa causa, nos termos da Cláusula 12ª; e (iii) "
        "adotar as medidas administrativas, extrajudiciais ou judiciais cabíveis para cobrança dos "
        "valores devidos, incluindo protesto de título e execução judicial, acrescidos de honorários "
        "advocatícios e despesas processuais."
    )
    pdf.clause_body(
        "5-A.5. Os valores relativos a aulas já ministradas ou a período de reserva de horário já "
        "usufruído são devidos independentemente da rescisão contratual posterior, não sendo objeto "
        "de estorno ou compensação."
    )

    # ── CLÁUSULA 6ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 6ª – DO UPGRADE E DA VEDAÇÃO AO DOWNGRADE")
    pdf.clause_body(
        "6.1. Durante a vigência contratual, será permitida exclusivamente a migração para planos de "
        "carga horária ou modalidade superior (\"upgrade\"), mediante ajuste proporcional do valor "
        "mensal e formalização por escrito."
    )
    pdf.clause_body(
        "6.2. A redução de plano, carga horária ou modalidade (\"downgrade\") somente será admitida no "
        "momento da renovação contratual, não sendo possível durante a vigência em curso, ressalvadas "
        "as hipóteses de suspensão temporária (Cláusula 7ª)."
    )

    # ── CLÁUSULA 7ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 7ª – DA SUSPENSÃO TEMPORÁRIA DO CONTRATO")
    pdf.clause_body(
        "7.1. O CONTRATANTE poderá solicitar a suspensão temporária das aulas por até 30 (trinta) "
        "dias corridos, limitada a 1 (uma) solicitação por semestre de vigência contratual, salvo em "
        "casos de força maior ou caso fortuito devidamente comprovados (Cláusula 13ª), hipótese em "
        "que a CONTRATADA avaliará o pedido com razoabilidade."
    )
    pdf.clause_body(
        "7.2. A solicitação deverá ser formalizada por e-mail ou WhatsApp institucional, com "
        "antecedência mínima de 7 (sete) dias corridos do início do período de suspensão pretendido."
    )
    pdf.clause_body(
        "7.3. A suspensão não isenta o CONTRATANTE do pagamento da mensalidade vigente, cuja "
        "finalidade precípua, nos termos da Cláusula 8ª, é a manutenção do Horário Reservado na "
        "agenda da CONTRATADA, e não a mera contraprestação por aulas isoladamente consideradas."
    )
    pdf.clause_body(
        "7.4. Durante o período de suspensão não haverá realização de aulas, reposições ou descontos "
        "proporcionais."
    )
    pdf.clause_body(
        "7.5. Encerrado o período de suspensão, as aulas serão retomadas automaticamente no mesmo dia "
        "e horário previamente contratados (Horário Reservado), independentemente de nova convocação."
    )
    pdf.clause_body(
        "7.6. A ausência de retomada das aulas ao final do período de suspensão, sem comunicação "
        "formal do CONTRATANTE, será interpretada como abandono contratual, sujeitando o CONTRATANTE "
        "às penalidades e obrigações financeiras previstas na Cláusula 12ª, sem prejuízo da "
        "manutenção da cobrança das mensalidades vincendas até a formalização da rescisão."
    )

    # ── CLÁUSULA 8ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 8ª – DA RESERVA DE HORÁRIO")
    pdf.clause_body(
        "8.1. As Partes reconhecem, expressamente, que a mensalidade paga pelo CONTRATANTE remunera, "
        "principalmente, a disponibilidade exclusiva do Horário Reservado na agenda da CONTRATADA, e "
        "não apenas o número de aulas individualmente ministradas em cada mês."
    )
    pdf.clause_body(
        "8.1-A. A reserva de horário constitui elemento essencial da formação do preço contratado. O "
        "valor mensal remunera, nesta ordem de relevância: (i) a disponibilidade do horário na agenda "
        "da CONTRATADA; (ii) a exclusividade desse horário em favor do CONTRATANTE; e (iii) o bloqueio "
        "permanente da vaga contra ocupação por terceiros durante toda a vigência contratual – e não, "
        "isoladamente, a efetiva realização da aula em cada semana."
    )
    pdf.clause_body(
        "8.2. O CONTRATANTE não adquire, por meio deste Contrato, um crédito de \"aulas avulsas\" a "
        "serem consumidas quando lhe convier, mas sim um espaço fixo e recorrente reservado em sua "
        "exclusividade, o qual permanece indisponível à contratação por terceiros durante toda a "
        "vigência contratual, independentemente do efetivo comparecimento do CONTRATANTE a cada sessão."
    )
    pdf.clause_body(
        "8.3. Em razão do disposto nesta cláusula, a ausência do CONTRATANTE a uma aula agendada – "
        "dentro ou fora do prazo de cancelamento previsto na Cláusula 9ª – não gera, por si só, "
        "direito à restituição, ao abatimento ou à compensação do valor correspondente, uma vez que o "
        "Horário Reservado permaneceu indisponível para terceiros independentemente do comparecimento."
    )

    # ── CLÁUSULA 9ª ───────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 9ª – DO CANCELAMENTO DE AULAS E DA REPOSIÇÃO")
    pdf.clause_body(
        "9.1. O CONTRATANTE poderá cancelar uma aula agendada mediante comunicação formal (e-mail ou "
        "WhatsApp institucional) com antecedência mínima de 12 (doze) horas em relação ao horário "
        "previsto de início da aula."
    )
    pdf.clause_body(
        "9.2. Cancelamentos comunicados dentro do prazo previsto no item 9.1 conferem ao CONTRATANTE "
        "o direito a 1 (uma) reposição por ocorrência, observadas as condições dos itens 9.4 a 9.7."
    )
    pdf.clause_body(
        "9.3. Cancelamentos comunicados fora do prazo de 12 (doze) horas, bem como o não comparecimento "
        "sem qualquer aviso prévio (\"no-show\"), serão considerados, para todos os efeitos, como aula "
        "ministrada, sendo devido o valor integral correspondente, sem direito à reposição, em razão "
        "da indisponibilidade do Horário Reservado a terceiros (Cláusula 8ª)."
    )
    pdf.clause_body(
        "9.4. As reposições, quando devidas nos termos do item 9.2, deverão ser agendadas e realizadas "
        "dentro do mesmo mês do cancelamento, mediante disponibilidade de agenda da CONTRATADA, sendo "
        "vedado o seu acúmulo ou transferência para meses subsequentes."
    )
    pdf.clause_body(
        "9.5. A não utilização da reposição dentro do prazo do item 9.4 importa em sua caducidade "
        "automática, sem direito a crédito, restituição ou compensação financeira."
    )
    pdf.clause_body(
        "9.6. Eventuais reposições concedidas fora das hipóteses previstas nesta cláusula, por mera "
        "liberalidade da CONTRATADA, não geram direito adquirido, tolerância ou precedente vinculante "
        "para ocorrências futuras."
    )
    pdf.clause_body(
        "9.6-A. As reposições previstas nesta Cláusula têm natureza exclusivamente pedagógica e jamais "
        "poderão ser convertidas em crédito financeiro, restituição, abatimento de mensalidade ou "
        "qualquer outra forma de compensação monetária, ainda que não utilizadas dentro do prazo do "
        "item 9.4."
    )
    pdf.clause_body(
        "9.7. Cancelamentos, faltas ou atrasos por parte da CONTRATADA são regidos pela Cláusula 10ª."
    )

    # ── CLÁUSULA 10ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 10ª – DAS FALTAS E ATRASOS")
    pdf.clause_body(
        "10.1. Atrasos do CONTRATANTE: em caso de atraso do CONTRATANTE para o início da aula, o "
        "tempo remanescente será integralmente utilizado até o horário final originalmente previsto, "
        "não havendo prorrogação, reposição ou desconto proporcional ao tempo perdido. Atrasos "
        "superiores a 20 (vinte) minutos, sem aviso prévio, serão equiparados a não comparecimento "
        "(\"no-show\"), nos termos do item 9.3."
    )
    pdf.clause_body(
        "10.2. Faltas e atrasos da CONTRATADA: em caso de ausência, atraso superior a 15 (quinze) "
        "minutos ou impossibilidade de realização da aula por responsabilidade exclusiva da "
        "CONTRATADA (incluindo do professor designado), será assegurada ao CONTRATANTE reposição "
        "integral, sem qualquer ônus adicional, a ser agendada em comum acordo dentro de até 30 "
        "(trinta) dias."
    )
    pdf.clause_body(
        "10.3. Modalidades Dupla e Small Group: a ausência de um dos participantes não suspende nem "
        "cancela a aula para os demais integrantes presentes, sendo devida a mensalidade integral por "
        "todos os participantes contratantes, aplicando-se a cada um, individualmente, as regras de "
        "cancelamento e reposição desta Cláusula e da Cláusula 9ª."
    )
    pdf.clause_body(
        "10.4. Empresas / Treinamentos Corporativos: as regras específicas de faltas, reposições e "
        "reagendamento para turmas corporativas observam, adicionalmente, o disposto na Cláusula 18ª."
    )

    # ── CLÁUSULA 11ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 11ª – DO RECESSO, FERIADOS E CALENDÁRIO")
    pdf.clause_body(
        "11.1. A CONTRATADA poderá estabelecer período de recesso de até 15 (quinze) dias corridos "
        "por semestre de vigência contratual, com comunicação prévia mínima de 15 (quinze) dias. "
        "Durante o recesso não haverá aulas, reposição ou desconto."
    )
    pdf.clause_body(
        "11.2. Aulas que coincidirem com feriados nacionais, estaduais ou municipais no local de "
        "prestação do serviço não serão realizadas, não havendo reposição ou desconto, salvo se de "
        "outra forma acordado expressamente entre as Partes."
    )
    pdf.clause_body(
        "11.3. Em razão da variação natural do número de semanas entre os meses do calendário civil "
        "(meses com 4 ou 5 semanas), a mensalidade contratada corresponde a um valor médio mensal "
        "fixo, permanecendo inalterada independentemente dessa variação, salvo os ajustes de recesso "
        "e feriados previstos nesta cláusula."
    )
    pdf.clause_body(
        "11.4. Em caso de ponto facultativo, a realização ou não da aula será definida mediante acordo "
        "prévio entre as Partes, prevalecendo, na ausência de acordo, a realização normal da aula."
    )

    # ── CLÁUSULA 12ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 12ª – DA RESCISÃO CONTRATUAL E DA DESISTÊNCIA")
    pdf.clause_body(
        f"12.1. Rescisão por iniciativa do CONTRATANTE: o CONTRATANTE poderá rescindir este Contrato "
        f"mediante aviso prévio por escrito (e-mail ou WhatsApp institucional), com antecedência "
        f"mínima de {notice_days} ({_extenso(notice_days)}) dias corridos, contados nos termos do item "
        "12.1-A, sem suspensão em finais de semana, feriados ou recessos."
    )
    pdf.clause_body(
        "12.1-A. Para todos os efeitos deste Contrato, a comunicação de rescisão, cancelamento ou "
        "qualquer outro aviso considera-se recebida na própria data de envio pelos canais oficiais "
        f"definidos na Cláusula 22ª, independentemente do momento em que a CONTRATADA efetivamente a "
        f"leia ou responda, sendo o dia do envio o termo inicial da contagem do prazo de "
        f"{notice_days} ({_extenso(notice_days)}) dias corridos do item 12.1."
    )
    pdf.clause_body(
        "12.2. Durante o prazo do aviso prévio, permanecem devidas as mensalidades correspondentes, "
        "sendo as aulas normalmente prestadas ou, a critério do CONTRATANTE e mediante concordância "
        "da CONTRATADA, dispensadas sem prejuízo do pagamento, uma vez que o Horário Reservado "
        "permanece indisponível a terceiros durante esse período (Cláusula 8ª)."
    )
    pdf.clause_body(
        "12.2-A. Ainda que o período do aviso prévio compreenda apenas parte de um Ciclo Mensal de "
        "Cobrança, permanecerá integralmente devida a mensalidade correspondente ao Ciclo Mensal de "
        "Cobrança já iniciado, sem direito a devolução ou cálculo proporcional de dias, nos termos da "
        "definição do item 5.1-A e da fundamentação da Cláusula 8ª."
    )
    pdf.clause_body(
        f"12.3. Formalizado o aviso prévio nos termos do item 12.1, e transcorrido o prazo de "
        f"{notice_days} ({_extenso(notice_days)}) dias, o Contrato será considerado rescindido sem incidência de multa "
        "sobre os valores vincendos remanescentes."
    )
    pdf.clause_body(
        f"12.4. Caso o CONTRATANTE opte pela rescisão antecipada imotivada, sem observância do aviso "
        f"prévio, incidirá multa compensatória equivalente a {fee}% (por cento) sobre o somatório das "
        "mensalidades vincendas até o término originalmente previsto para a vigência contratual, ou "
        f"sobre {fee}% (por cento) de 1 (uma) mensalidade caso reste apenas 1 (um) mês para o término, "
        "prevalecendo o menor valor entre as duas hipóteses, em observância à vedação de vantagem "
        "desproporcional (art. 51, IV, do CDC)."
    )
    pdf.clause_body(
        "12.4-A. A multa compensatória prevista no item 12.4 e a mensalidade devida durante o prazo do "
        "aviso prévio, quando este for regularmente concedido nos termos do item 12.1, constituem "
        "institutos jurídicos distintos e não cumulativos entre si em relação ao mesmo período: a "
        "mensalidade remunera a reserva do Horário Reservado efetivamente mantida durante o prazo de "
        "aviso prévio (item 12.2), ao passo que a multa compensatória tem natureza indenizatória e "
        "somente incide na hipótese alternativa de rescisão sem observância desse aviso prévio (item "
        "12.4). Não haverá, portanto, cobrança simultânea de mensalidade e de multa compensatória "
        "referentes a um mesmo Ciclo Mensal de Cobrança."
    )
    pdf.clause_body(
        "12.5. Desistência tácita ou abandono: a mera desistência do CONTRATANTE, sem comunicação "
        "formal de rescisão, não extingue automaticamente as obrigações financeiras assumidas neste "
        "Contrato. Decorridos 30 (trinta) dias consecutivos de ausência não comunicada e sem "
        "pagamento, a CONTRATADA poderá notificar o CONTRATANTE e, não havendo resposta em 5 (cinco) "
        "dias úteis, considerar o Contrato rescindido por abandono, aplicando-se a multa prevista no "
        "item 12.4 sobre o saldo remanescente, sem prejuízo da cobrança dos valores já vencidos."
    )
    pdf.clause_body(
        "12.6. Rescisão por iniciativa da CONTRATADA: a CONTRATADA poderá rescindir este Contrato, "
        "mediante notificação por escrito, nas hipóteses de: (i) inadimplência não sanada nos termos "
        "da Cláusula 5ª-A; (ii) conduta inadequada do CONTRATANTE, nos termos da Cláusula 21ª; ou "
        "(iii) descumprimento de obrigação essencial deste Contrato, hipóteses em que não será devida "
        "qualquer multa pela CONTRATADA, permanecendo devidos os valores vencidos e não pagos."
    )
    pdf.clause_body(
        "12.7. Rescisão imotivada por iniciativa da CONTRATADA: caso a CONTRATADA opte por encerrar a "
        "prestação dos Serviços sem justa causa antes do término da vigência, restituirá ao "
        "CONTRATANTE, proporcionalmente, eventual valor pago antecipadamente e ainda não usufruído, "
        "sem prejuízo de outras medidas cabíveis."
    )

    # ── CLÁUSULA 13ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 13ª – DO CASO FORTUITO E DA FORÇA MAIOR")
    pdf.clause_body(
        "13.1. Nenhuma das Partes será responsabilizada por atraso, falha ou impossibilidade de "
        "realização de aula decorrente de caso fortuito ou força maior, incluindo, "
        "exemplificativamente: quedas de conexão à internet, interrupção de fornecimento de energia "
        "elétrica, mau funcionamento de hardware (computador, celular, tablet), indisponibilidade ou "
        "instabilidade de plataformas de videoconferência, eventos climáticos extremos, calamidade "
        "pública ou determinação de autoridade competente."
    )
    pdf.clause_body(
        "13.2. Verificada a impossibilidade por caso fortuito ou força maior imputável à CONTRATADA "
        "(ou ao professor designado), aplica-se o direito de reposição previsto no item 10.2. Sendo o "
        "impedimento imputável ao CONTRATANTE, aplicam-se as regras de cancelamento e reposição da "
        "Cláusula 9ª, salvo situação excepcional e devidamente comprovada, a critério razoável da "
        "CONTRATADA."
    )
    pdf.clause_body(
        "13.3. Quedas momentâneas de internet, instabilidades, travamentos ou interrupções de conexão "
        "com duração inferior a 10 (dez) minutos, cumulados ou isolados dentro de uma mesma aula, são "
        "consideradas falhas técnicas de curta duração e não geram, automaticamente, direito à "
        "reposição integral da aula, devendo o tempo perdido ser recuperado, sempre que tecnicamente "
        "possível, dentro da própria sessão ou mediante extensão pontual combinada entre as Partes. "
        "Interrupções somadas iguais ou superiores a 10 (dez) minutos, imputáveis à CONTRATADA ou à "
        "plataforma por ela indicada, seguem a regra de reposição do item 10.2."
    )

    # ── CLÁUSULA 14ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 14ª – DA CONFIDENCIALIDADE (NDA)")
    pdf.clause_body(
        "14.1. As Partes reconhecem como confidencial toda e qualquer informação, verbal ou escrita, "
        "técnica, comercial, estratégica, financeira ou pessoal, trocada em razão da execução deste "
        "Contrato, incluindo conteúdos de aula, materiais didáticos, informações corporativas do "
        "CONTRATANTE (quando pessoa jurídica) e dados pessoais (\"Informações Confidenciais\")."
    )
    pdf.clause_body(
        "14.2. É vedado às Partes o compartilhamento, a reprodução, a divulgação a terceiros ou o uso "
        "indevido, para finalidade diversa da execução deste Contrato, de qualquer Informação "
        "Confidencial, por qualquer meio de comunicação, físico ou digital."
    )
    pdf.clause_body(
        "14.3. Excetuam-se do dever de confidencialidade as informações que: (i) já sejam de domínio "
        "público sem violação desta cláusula; (ii) sejam exigidas por lei, ordem judicial ou "
        "autoridade competente; ou (iii) sejam necessárias à cobrança de valores devidos ou à defesa "
        "de direitos das Partes em âmbito administrativo ou judicial."
    )
    pdf.clause_body(
        "14.4. Esta obrigação de confidencialidade vigora por prazo indeterminado, permanecendo "
        "válida mesmo após o término, a qualquer título, deste Contrato."
    )

    # ── CLÁUSULA 14ª-A ────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 14ª-A – DA NÃO CONTRATAÇÃO DIRETA DE PROFISSIONAIS (NÃO ALICIAMENTO)")
    pdf.clause_body(
        "14-A.1. Durante a vigência deste Contrato e por 12 (doze) meses após seu término, o "
        "CONTRATANTE compromete-se a não contratar, direta ou indiretamente, por conta própria ou por "
        "interposta pessoa, os professores, consultores ou colaboradores da CONTRATADA com os quais "
        "tenha tido contato efetivo em razão da execução deste Contrato, para prestação dos mesmos "
        "serviços educacionais objeto deste instrumento, fora da estrutura da CONTRATADA, salvo "
        "autorização prévia e expressa desta."
    )
    pdf.clause_body(
        "14-A.2. Esta cláusula não restringe, em qualquer hipótese, o direito do CONTRATANTE de "
        "contratar livremente os serviços de qualquer outro prestador de ensino de artes marciais de sua "
        "escolha, tampouco de encerrar este Contrato nos termos da Cláusula 12ª; sua finalidade "
        "exclusiva é resguardar o investimento da CONTRATADA na formação, capacitação e alocação de "
        "sua equipe pedagógica, sem restringir a livre concorrência ou a liberdade de escolha do "
        "consumidor."
    )
    pdf.clause_body(
        "14-A.3. O descumprimento desta cláusula sujeita o CONTRATANTE ao pagamento de indenização à "
        "CONTRATADA equivalente a 3 (três) vezes o valor da última mensalidade contratada, sem "
        "prejuízo da comprovação e cobrança de eventuais perdas e danos superiores a esse montante."
    )

    # ── CLÁUSULA 15ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 15ª – DA PROPRIEDADE INTELECTUAL")
    pdf.clause_body(
        "15.1. Todo o conteúdo pedagógico desenvolvido, adaptado ou disponibilizado pela CONTRATADA – "
        "incluindo, sem limitação, apostilas, PDFs, slides, vídeos, gravações de aula, roteiros, "
        "exercícios, avaliações e a metodologia proprietária (\"Materiais\") – constitui propriedade "
        "intelectual exclusiva da CONTRATADA, protegida pela Lei nº 9.610/1998 (Lei de Direitos "
        "Autorais)."
    )
    pdf.clause_body(
        "15.2. Os Materiais são disponibilizados ao CONTRATANTE em licença de uso pessoal, não "
        "exclusiva e intransferível, restrita à finalidade de estudo individual durante a vigência "
        "deste Contrato, sendo vedadas a reprodução, distribuição, revenda, publicação, engenharia "
        "reversa da metodologia ou qualquer forma de exploração comercial, total ou parcial, sem "
        "autorização prévia e por escrito da CONTRATADA."
    )
    pdf.clause_body(
        "15.3. A violação desta cláusula sujeita o infrator às sanções cíveis e criminais previstas "
        "na legislação de direitos autorais, sem prejuízo da rescisão contratual imediata por justa "
        "causa e da reparação integral de perdas e danos."
    )
    pdf.clause_body(
        "15.4. Gravações de aula eventualmente realizadas pela CONTRATADA para fins pedagógicos ou de "
        "controle de qualidade são de sua propriedade, podendo ser compartilhadas com o próprio "
        "CONTRATANTE mediante solicitação, vedado o uso por terceiros."
    )

    # ── CLÁUSULA 16ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 16ª – DA PROTEÇÃO DE DADOS PESSOAIS (LGPD)")
    pdf.clause_body(
        "16.1. A CONTRATADA, na qualidade de controladora, tratará os dados pessoais do CONTRATANTE "
        "(nome, CPF, e-mail, telefone, dados de pagamento e demais informações fornecidas) "
        "exclusivamente para as finalidades de execução deste Contrato, cumprimento de obrigações "
        "legais e regulatórias, exercício regular de direitos e, mediante consentimento específico, "
        "para fins de comunicação institucional e divulgação de materiais promocionais."
    )
    pdf.clause_body(
        "16.2. O tratamento observará os princípios e as bases legais da Lei nº 13.709/2018 (LGPD), "
        "notadamente a execução de contrato (art. 7º, V), o cumprimento de obrigação legal (art. 7º, "
        "II) e o legítimo interesse (art. 7º, IX), sendo adotadas medidas técnicas e administrativas "
        "razoáveis para proteção dos dados contra acessos não autorizados e situações acidentais ou "
        "ilícitas."
    )
    pdf.clause_body(
        "16.3. Os dados poderão ser compartilhados com prestadores de serviço estritamente "
        "necessários à operação do negócio (processadores de pagamento, plataformas de "
        "videoconferência e ferramentas de gestão), sempre resguardado o dever de confidencialidade."
    )
    pdf.clause_body(
        "16.4. O CONTRATANTE, na qualidade de titular, poderá exercer a qualquer tempo os direitos "
        "previstos no art. 18 da LGPD (confirmação, acesso, correção, portabilidade, eliminação, "
        "entre outros), mediante solicitação ao canal de atendimento da CONTRATADA."
    )
    pdf.clause_body(
        "16.5. Os dados serão mantidos pelo prazo necessário ao cumprimento das finalidades informadas "
        "e das obrigações legais, fiscais e contratuais aplicáveis, sendo eliminados ou anonimizados "
        "após esse período, ressalvadas as hipóteses legais de retenção."
    )

    # ── CLÁUSULA 17ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 17ª – DO USO DE IMAGEM E DEPOIMENTOS")
    pdf.clause_body(
        "17.1. A eventual captura de imagem, voz ou depoimento do CONTRATANTE, para fins de divulgação "
        "institucional da CONTRATADA (site, redes sociais e materiais de marketing), somente ocorrerá "
        "mediante autorização prévia, expressa e específica, formalizada em termo de uso de imagem "
        "apartado, não se presumindo tal autorização pela simples celebração deste Contrato."
    )
    pdf.clause_body(
        "17.2. A autorização de uso de imagem, quando concedida, poderá ser revogada a qualquer tempo "
        "pelo CONTRATANTE, mediante comunicação por escrito, cessando a utilização de novas peças a "
        "partir do recebimento da revogação, ressalvado o material já veiculado publicamente até essa "
        "data."
    )
    pdf.clause_body(
        "17.3. É vedada a utilização de imagem, voz ou depoimento do CONTRATANTE para finalidade "
        "diversa daquela expressamente autorizada."
    )

    # ── CLÁUSULA 18ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 18ª – DAS DISPOSIÇÕES ESPECÍFICAS PARA EMPRESAS E TREINAMENTOS CORPORATIVOS")
    pdf.clause_body(
        "18.1. Quando o CONTRATANTE for pessoa jurídica, ou quando os Serviços forem prestados no "
        "formato \"in-company\"/corporativo, aplicam-se, além das demais cláusulas deste Contrato no "
        "que forem compatíveis, as disposições específicas desta Cláusula, que prevalecem em caso de "
        "conflito."
    )
    pdf.clause_body(
        "18.2. O número de colaboradores participantes, a carga horária total, o cronograma e os "
        "objetivos do treinamento serão detalhados em Proposta Comercial ou Anexo específico, que "
        "passa a integrar este Contrato para todos os fins."
    )
    pdf.clause_body(
        "18.3. A substituição de colaboradores participantes ao longo do programa poderá ocorrer "
        "mediante comunicação prévia à CONTRATADA, sem alteração do valor contratado, desde que "
        "respeitado o número total de vagas."
    )
    pdf.clause_body(
        "18.4. Cancelamentos e reagendamentos de turmas corporativas seguem, no que couber, as regras "
        "da Cláusula 9ª, aplicadas por turma e não individualmente por colaborador, exceto quando o "
        "formato contratado for individual (VIP corporativo)."
    )
    pdf.clause_body(
        "18.5. O faturamento poderá ser realizado contra a pessoa jurídica CONTRATANTE, mediante "
        "emissão de nota fiscal, observadas as condições de pagamento pactuadas na Proposta Comercial."
    )
    pdf.clause_body(
        "18.6. Relatórios de desempenho e frequência dos colaboradores poderão ser disponibilizados ao "
        "gestor responsável da empresa CONTRATANTE, resguardada a confidencialidade de conteúdos "
        "pessoais sensíveis eventualmente discutidos em aula."
    )
    pdf.clause_body(
        "18.7. A CONTRATADA poderá substituir o professor ou consultor designado para a turma ou "
        "programa corporativo por necessidade operacional (férias, afastamento, desligamento, "
        "realocação interna ou reforço de qualificação), sem que tal substituição configure "
        "descumprimento contratual, desde que assegurada a continuidade pedagógica e a manutenção do "
        "padrão de qualidade dos Serviços, mediante comunicação prévia ao gestor responsável do "
        "CONTRATANTE sempre que possível."
    )

    # ── CLÁUSULA 19ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 19ª – DAS DISPOSIÇÕES ESPECÍFICAS PARA PEQUENOS GRUPOS E AULA VIP")
    pdf.clause_body(
        "19.1. Aula VIP (individual): o conteúdo, o ritmo e o cronograma pedagógico são integralmente "
        "personalizados para o CONTRATANTE, observadas as regras gerais deste Contrato."
    )
    pdf.clause_body(
        "19.2. Dupla (Duo): o conteúdo pedagógico é compartilhado entre os dois participantes, sendo "
        "cada participante parte contratante independente para fins de cobrança e de "
        "cancelamento/reposição, salvo estipulação diversa constante da Proposta Comercial."
    )
    pdf.clause_body(
        "19.3. Small Group (4 a 6 alunos): a formação da turma, uma vez iniciada, será mantida durante "
        "o período contratado, ainda que ocorra a saída de um ou mais participantes, não sendo devida "
        "a redução proporcional do valor aos participantes remanescentes em razão desse fato, salvo se "
        "a saída reduzir a turma a número inferior a 3 (três) participantes, hipótese em que a "
        "CONTRATADA poderá propor reenquadramento de modalidade ou de valor, mediante comunicação "
        "prévia."
    )
    pdf.clause_body(
        "19.4. Nas modalidades Dupla e Small Group, o conteúdo pedagógico é definido com base no nível "
        "médio da turma, podendo a CONTRATADA sugerir, a qualquer tempo, reenquadramento de modalidade "
        "caso identifique defasagem relevante de nível entre participantes."
    )

    # ── CLÁUSULA 20ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 20ª – DAS OBRIGAÇÕES DAS PARTES")
    pdf.clause_body(
        "20.1. Constituem obrigações da CONTRATADA: (i) prestar os Serviços com qualidade técnica, "
        "ética, profissionalismo e pontualidade; (ii) disponibilizar professor qualificado para a "
        "modalidade contratada; (iii) manter sigilo sobre as informações do CONTRATANTE, nos termos "
        "da Cláusula 14ª; e (iv) comunicar previamente qualquer alteração relevante nas condições de "
        "prestação dos Serviços."
    )
    pdf.clause_body(
        "20.2. Constituem obrigações do CONTRATANTE: (i) efetuar o pagamento das mensalidades nos "
        "prazos e condições pactuados; (ii) respeitar os horários agendados e os prazos de "
        "cancelamento previstos; (iii) participar ativamente das aulas, em ambiente adequado e com "
        "equipamento compatível; (iv) fornecer informações corretas e atualizadas; e (v) zelar pelo "
        "uso adequado dos Materiais disponibilizados, nos termos da Cláusula 15ª."
    )

    # ── CLÁUSULA 21ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 21ª – DA CONDUTA")
    pdf.clause_body(
        "21.1. A CONTRATADA poderá rescindir o Contrato de forma imediata e unilateral, mediante "
        "simples comunicação, em caso de comportamento inadequado, ofensivo, assediante, "
        "desrespeitoso ou de qualquer conduta incompatível com a relação profissional, seja por parte "
        "do CONTRATANTE, seja por parte de colaboradores indicados por CONTRATANTE pessoa jurídica, "
        "sem prejuízo da manutenção das obrigações financeiras já vencidas e das vincendas até a data "
        "da rescisão."
    )
    pdf.clause_body(
        "21.1-A. Incluem-se expressamente, sem prejuízo de outras condutas de gravidade equivalente, "
        "como hipóteses ensejadoras da rescisão imediata prevista no item 21.1: (i) assédio moral; "
        "(ii) assédio sexual; (iii) discriminação de qualquer natureza (racial, de gênero, religiosa, "
        "de orientação sexual, etária ou de origem); (iv) ameaças; (v) ofensas públicas; e (vi) "
        "difamação, injúria ou calúnia contra a CONTRATADA, seus professores ou colaboradores, "
        "inclusive em redes sociais ou meios digitais."
    )
    pdf.clause_body(
        "21.2. Nesta hipótese, não será devida qualquer restituição de valores já pagos, sem prejuízo "
        "do direito da CONTRATADA de pleitear indenização por eventuais danos decorrentes da conduta."
    )

    # ── CLÁUSULA 22ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 22ª – DA COMUNICAÇÃO OFICIAL ENTRE AS PARTES")
    pdf.clause_body(
        "22.1. Para todos os efeitos deste Contrato – incluindo notificações, cancelamentos, "
        "solicitações de suspensão, avisos de rescisão e comunicações de cobrança –, serão "
        "considerados canais oficiais de comunicação o e-mail institucional e o número de WhatsApp "
        "corporativo informados pela CONTRATADA, bem como o e-mail e o WhatsApp cadastrados pelo "
        "CONTRATANTE na identificação das Partes."
    )
    pdf.clause_body(
        "22.2. Para todos os efeitos deste Contrato, a comunicação enviada aos canais oficiais aqui "
        "definidos considera-se recebida na própria data de envio, independentemente do momento em que "
        "seja efetivamente lida ou respondida pela Parte destinatária, salvo prova de "
        "indisponibilidade técnica do canal oficial atribuível exclusivamente à Parte remetente."
    )
    pdf.clause_body(
        "22.3. Comunicações realizadas por canais diversos dos indicados nesta cláusula (por exemplo, "
        "redes sociais pessoais ou terceiros não autorizados) não produzem efeitos formais para fins "
        "contratuais."
    )

    # ── CLÁUSULA 23ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 23ª – DA ASSINATURA ELETRÔNICA")
    pdf.clause_body(
        "23.1. Nos termos do art. 10, §2º, da Medida Provisória nº 2.200-2/2001, e da Lei nº "
        "14.063/2020, as Partes reconhecem como plenamente válida, eficaz e vinculante a assinatura "
        "eletrônica do presente Contrato, realizada por meio de plataforma digital de assinatura "
        "eletrônica, dispensando-se a assinatura física e o reconhecimento de firma."
    )
    pdf.clause_body(
        "23.2. As Partes declaram estar cientes de que a plataforma de assinatura registra elementos "
        "de autenticação (endereço IP, data, hora e, quando disponível, geolocalização), que servem "
        "como evidência adicional de autoria e integridade do documento."
    )

    # ── CLÁUSULA 24ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 24ª – DA MEDIAÇÃO E RESOLUÇÃO DE CONFLITOS")
    pdf.clause_body(
        "24.1. As Partes comprometem-se a buscar, previamente a qualquer medida judicial, a resolução "
        "amigável de eventuais controvérsias decorrentes deste Contrato, mediante tentativa de "
        "composição direta ou, não havendo êxito em até 15 (quinze) dias, mediação extrajudicial, nos "
        "termos da Lei nº 13.140/2015, podendo ser conduzida por câmara de mediação de livre escolha "
        "das Partes ou pelos Centros Judiciários de Solução de Conflitos e Cidadania (CEJUSC)."
    )
    pdf.clause_body(
        "24.2. A tentativa de mediação não obsta o ajuizamento de medidas urgentes ou cautelares, "
        "tampouco impede a cobrança judicial de valores incontroversos."
    )

    # ── CLÁUSULA 25ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 25ª – DO FORO")
    pdf.clause_body(
        f"25.1. Fica eleito o foro da Comarca de {foro_city} - {foro_state} para dirimir quaisquer "
        "controvérsias oriundas deste Contrato, com renúncia expressa a qualquer outro, por mais "
        "privilegiado que seja, ressalvada a competência do foro do domicílio do CONTRATANTE "
        "consumidor, quando de aplicação cogente e obrigatória nos termos do Código de Defesa do "
        "Consumidor."
    )

    # ── CLÁUSULA 26ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 26ª – DAS DISPOSIÇÕES GERAIS")
    pdf.clause_body(
        "26.1. Este Contrato não estabelece qualquer vínculo empregatício, societário, de "
        "representação ou de parceria entre as Partes, tratando-se de relação estritamente de "
        "prestação de serviços autônomos."
    )
    pdf.clause_body(
        "26.2. A tolerância de uma Parte quanto ao eventual descumprimento de qualquer cláusula pela "
        "outra não implicará novação, renúncia ou alteração das condições pactuadas, constituindo "
        "mera liberalidade."
    )
    pdf.clause_body(
        "26.3. Caso qualquer disposição deste Contrato seja considerada nula ou ineficaz por "
        "autoridade competente, as demais disposições permanecerão em pleno vigor, devendo as Partes "
        "buscar, na medida do possível, ajuste que preserve a intenção original da cláusula afetada."
    )
    pdf.clause_body(
        "26.4. Este Contrato representa a integralidade do acordo entre as Partes quanto ao seu "
        "objeto, substituindo entendimentos, propostas e comunicações anteriores sobre a mesma "
        "matéria, ressalvados os Anexos e Propostas Comerciais expressamente referenciados."
    )
    pdf.clause_body(
        "26.5. Alterações a este Contrato somente produzirão efeitos se formalizadas por escrito e "
        "mediante aceite de ambas as Partes, inclusive por meio dos canais oficiais de comunicação "
        "definidos na Cláusula 22ª."
    )

    # ── CLÁUSULA 27ª ──────────────────────────────────────────────────────────
    pdf.clause_title("CLÁUSULA 27ª – DA DECLARAÇÃO DE CIÊNCIA E ACEITE")
    pdf.clause_body(
        "27.1. O CONTRATANTE declara que leu integralmente o presente Contrato, que compreendeu o "
        "sentido e o alcance de todas as suas cláusulas – especialmente aquelas referentes à reserva "
        "exclusiva de horário, à mensalidade e ao Ciclo Mensal de Cobrança, ao cancelamento e à "
        "reposição de aulas, ao aviso prévio e à multa rescisória, à inadimplência, à propriedade "
        "intelectual e à comunicação oficial entre as Partes –, manifestando, com a assinatura deste "
        "instrumento, seu aceite livre, consciente e informado a todas as condições nele "
        "estabelecidas."
    )
    pdf.clause_body(
        "27.2. Eventuais dúvidas sobre qualquer cláusula deste Contrato deveriam ter sido esclarecidas "
        "pelo CONTRATANTE junto à CONTRATADA antes da assinatura, não sendo a posterior alegação de "
        "desconhecimento apta, por si só, a afastar a validade ou a eficácia de qualquer disposição "
        "contratual."
    )

    # ── FECHO + ASSINATURAS ───────────────────────────────────────────────────
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(*_GRAY_TEXT)
    pdf.multi_cell(0, 5.2,
        _safe(
            "E, por estarem justas e contratadas, as Partes firmam o presente instrumento, em formato "
            "digital, por meio de assinatura eletrônica, nos termos da Cláusula 23ª."
        ),
        align="J")
    pdf.ln(2)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, _safe(f"{foro_city} - {foro_state}, {_fmt_date(generated_on)}."),
             new_x="LMARGIN", new_y="NEXT")

    # ── CAMPOS DE ASSINATURA (capturados p/ DocuSeal) ─────────────────────────
    # Espaço em branco generoso ANTES da linha — é onde o campo de assinatura
    # do DocuSeal será posicionado (acima da linha, não sobre o texto abaixo).
    pdf.ln(24)
    usable = pdf.w - pdf.l_margin - pdf.r_margin
    col = usable / 2
    gap = 12

    # Se a linha de assinatura cairia colada ao rodapé, quebra pra próxima página
    # (line()/set_xy não disparam auto page-break; a área gravada no JSON tem de
    # apontar pra dentro da página).
    if pdf.get_y() + 30 > pdf.h - pdf.b_margin:
        pdf.add_page()
        pdf.ln(24)

    sig_line_y_mm = pdf.get_y()
    sig_page = pdf.page

    pdf.set_draw_color(100, 100, 100)
    pdf.set_line_width(0.3)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + col - gap, pdf.get_y())
    pdf.set_x(pdf.l_margin + col + gap)
    pdf.line(pdf.l_margin + col + gap, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(50, 50, 50)
    pdf.cell(col, 5, _safe(school_name), align="C")
    pdf.cell(col, 5, _safe(student_name), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(130, 130, 130)
    pdf.cell(col, 5, "CONTRATADA", align="C")
    pdf.cell(col, 5, "CONTRATANTE", align="C", new_x="LMARGIN", new_y="NEXT")

    # ── CAMPO DE CPF DO CONTRATANTE ───────────────────────────────────────────
    pdf.ln(4)
    if pdf.get_y() + 10 > pdf.h - pdf.b_margin:
        pdf.add_page()
    cpf_line_y_mm = pdf.get_y()
    cpf_page = pdf.page

    pdf.set_text_color(80, 80, 80)
    pdf.set_font("Helvetica", "", 8.5)
    cpf_x_start = pdf.l_margin + col + gap
    pdf.set_xy(cpf_x_start, cpf_line_y_mm)
    pdf.cell(15, 5, "CPF/CNPJ:", align="L")
    pdf.set_draw_color(160, 160, 160)
    pdf.set_line_width(0.2)
    underline_x_start = cpf_x_start + 16
    underline_y = cpf_line_y_mm + 4
    pdf.line(underline_x_start, underline_y, pdf.w - pdf.r_margin, underline_y)

    # Áreas normalizadas (0-1) dos campos do CONTRATANTE — mesmo formato que
    # docuseal.py::_load_field_areas espera. NÃO alterar as chaves.
    page_h_mm = pdf.h
    x_mm = pdf.l_margin + col + gap
    sig_box_h_mm = 16
    sig_area = {
        "page": sig_page - 1,
        "x": round(x_mm / pdf.w, 4),
        "y": round((sig_line_y_mm - sig_box_h_mm) / page_h_mm, 4),
        "w": round((pdf.w - pdf.r_margin - x_mm) / pdf.w, 4),
        "h": round(sig_box_h_mm / page_h_mm, 4),
    }
    cpf_box_h_mm = 5
    cpf_area = {
        "page": cpf_page - 1,
        "x": round(underline_x_start / pdf.w, 4),
        "y": round((underline_y - cpf_box_h_mm) / page_h_mm, 4),
        "w": round((pdf.w - pdf.r_margin - underline_x_start) / pdf.w, 4),
        "h": round(cpf_box_h_mm / page_h_mm, 4),
    }

    # ── ANEXO I — FICHA DE CONTRATAÇÃO ────────────────────────────────────────
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*_DARK_BLUE)
    pdf.cell(0, 7, "ANEXO I - FICHA DE CONTRATACAO", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.set_text_color(*_GRAY_TEXT)
    pdf.multi_cell(0, 5,
        _safe(
            "O presente Anexo é parte integrante e indissociável do Contrato de Prestação de Serviços "
            "Educacionais firmado entre as Partes, detalhando as condições específicas da contratação."
        ),
        align="J")
    pdf.ln(3)

    duracao = f"{_months_label(n_months)} meses" if n_months else "Indeterminado"
    pdf.anexo_row("Modalidade", modality)
    pdf.anexo_row("Plano / Serviço", service_description)
    pdf.anexo_row("Valor mensal", _fmt_currency(monthly_value) if monthly_value else None)
    pdf.anexo_row("Dia da semana", class_weekday)
    pdf.anexo_row("Horário Reservado", horario_reservado if (class_weekday or class_time) else class_time)
    pdf.anexo_row("Professor(a)", teacher_name)
    pdf.anexo_row("Plataforma", plataforma if format_online else "Presencial")
    pdf.anexo_row("Dia de vencimento", str(billing_day) if billing_day else None)
    pdf.anexo_row("Data de início", _fmt_date(valid_from) if valid_from else None)
    pdf.anexo_row("Data de término", _fmt_date(valid_until) if valid_until else None)
    pdf.anexo_row("Duração do contrato", duracao)
    pdf.anexo_row("Observações", notes)

    pdf.ln(6)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*_GRAY_TEXT)
    pdf.cell(0, 5, _safe(f"{foro_city} - {foro_state}, {_fmt_date(generated_on)}."),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(16)
    pdf.set_draw_color(100, 100, 100)
    pdf.set_line_width(0.3)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + col - gap, pdf.get_y())
    pdf.set_x(pdf.l_margin + col + gap)
    pdf.line(pdf.l_margin + col + gap, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(50, 50, 50)
    pdf.cell(col, 5, _safe(school_name), align="C")
    pdf.cell(col, 5, _safe(student_name), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(130, 130, 130)
    pdf.cell(col, 5, "CONTRATADA", align="C")
    pdf.cell(col, 5, "CONTRATANTE", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.output(str(filepath))

    import json as _json
    (dest_dir / f"{contract_id}.json").write_text(_json.dumps({
        "signature": sig_area,
        "cpf": cpf_area,
    }))

    return f"contracts/{tenant_id}/{contract_id}.pdf"
