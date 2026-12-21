"""
Geração de PDF de certificado usando fpdf2.
Usa o PNG do template como fundo e sobrepõe texto com fontes TTF elegantes:
  - GreatVibes (cursiva) para o nome do aluno
  - Cinzel (serif clássica) para título e subtítulo
  - Lato (sans-serif leve) para o parágrafo de corpo
"""
from pathlib import Path

from fpdf import FPDF

from app.models.certificate import Certificate

_UPLOADS_DIR = Path("/app/uploads")
_STATIC_DIR  = Path("/app/app/static")

_NAVY = (13, 32, 96)
_GRAY = (90, 90, 90)

# Dimensões A4 landscape em mm
_W, _H = 297.0, 210.0

_LATIN1_FIXES = str.maketrans({
    "–": "-", "—": "-",
    "‘": "'", "’": "'",
    "“": '"', "”": '"',
    "…": "...", " ": " ",
    "ê": "e", "é": "e", "ã": "a",
    "ç": "c", "õ": "o", "í": "i",
    "ú": "u", "â": "a", "ó": "o",
    "î": "i", "ô": "o", "à": "a",
    "É": "E", "Ã": "A", "Ç": "C",
    "Õ": "O", "Ú": "U",
})


def _s(text: str) -> str:
    return str(text).translate(_LATIN1_FIXES)


def _fmt_date(d) -> str:
    return d.strftime("%d/%m/%Y")


def _build_pdf(cert: Certificate) -> FPDF:
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    # ── Fundo: PNG do template ──────────────────────────────────────────────
    template = _STATIC_DIR / "certificate_template.png"
    pdf.image(str(template), x=0, y=0, w=_W, h=_H)

    # ── Registra fontes TTF ─────────────────────────────────────────────────
    fonts = _STATIC_DIR / "fonts"
    pdf.add_font("GreatVibes", "", str(fonts / "GreatVibes.ttf"))
    pdf.add_font("Cinzel",     "", str(fonts / "Cinzel-Regular.ttf"))
    pdf.add_font("Lato",       "", str(fonts / "Lato-Regular.ttf"))

    # ── "ESTE CERTIFICADO COMPROVA QUE" ────────────────────────────────────
    pdf.set_font("Cinzel", "", 9)
    pdf.set_text_color(*_GRAY)
    pdf.set_xy(0, 63)
    pdf.cell(_W, 0, "ESTE CERTIFICADO COMPROVA QUE", align="C")

    # ── Nome do aluno (GreatVibes cursiva) ──────────────────────────────────
    # Auto-shrink: reduz fonte até o nome caber em 230mm de largura
    name = _s(cert.student_name)
    font_size = 54
    pdf.set_font("GreatVibes", "", font_size)
    while pdf.get_string_width(name) > 230 and font_size > 30:
        font_size -= 2
        pdf.set_font("GreatVibes", "", font_size)

    pdf.set_text_color(*_NAVY)
    pdf.set_xy(0, 84)
    pdf.cell(_W, 0, name, align="C")

    # ── Parágrafo de corpo (Lato, caps, navy) ──────────────────────────────
    course  = _s(cert.course_name).upper()
    level   = _s(cert.level).upper()
    issuer  = _s(cert.issued_by).upper()
    d_start = _fmt_date(cert.course_start)
    d_end   = _fmt_date(cert.course_end)
    d_emit  = _fmt_date(cert.issued_at)

    body = (
        f"CONCLUIU COM EXITO O CURSO DE {course}, NO NIVEL {level},\n"
        f"MINISTRADO POR {issuer},\n"
        f"REALIZADO ENTRE {d_start} E {d_end}.\n"
        f"DURANTE O PERIODO DO CURSO, O(A) ALUNO(A) DEMONSTROU\n"
        f"PARTICIPACAO, DEDICACAO E DESEMPENHO SATISFATORIOS,\n"
        f"CUMPRINDO TODOS OS REQUISITOS ESTABELECIDOS.\n"
        f"EMITIDO EM {d_emit}."
    )

    pdf.set_font("Lato", "", 13)
    pdf.set_text_color(*_NAVY)
    pdf.set_xy(35, 100)
    pdf.multi_cell(227, 8, body, align="C")

    # ── "por [escola]" — abaixo da linha de assinatura do template ──────────
    pdf.set_font("Lato", "", 9)
    pdf.set_text_color(*_GRAY)
    pdf.set_xy(0, 176)
    pdf.cell(_W, 0, _s(f"por {cert.issued_by}"), align="C")

    return pdf


def generate_certificate_pdf(cert: Certificate) -> Path:
    """Gera o PDF do certificado usando o template PNG como fundo. Retorna o caminho."""
    out_dir = _UPLOADS_DIR / "certificates" / str(cert.tenant_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{cert.id}.pdf"

    pdf = _build_pdf(cert)
    pdf.output(str(out_path))
    return out_path
