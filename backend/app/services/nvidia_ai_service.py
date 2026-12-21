"""
Integração com NVIDIA NIM (moonshotai/kimi-k2) para análises de retenção e risco de evasão.

Funções:
  - get_evasion_risk   → score 0–100 de risco de abandono do aluno
  - get_health_score   → score consolidado de engajamento do aluno

Usa httpx (já dependência do projeto). Sem streaming — espera resposta completa.
Modo simulado ativo se NVIDIA_API_KEY não configurada.
"""
import json
import logging
from datetime import date, datetime, timedelta

import httpx

from app.core.config import settings

_log = logging.getLogger(__name__)

_SIMULATED_RISK = {
    "score": 0,
    "level": "simulado",
    "factors": ["API key NVIDIA não configurada — resultado simulado"],
    "recommendation": "Configure NVIDIA_API_KEY no .env para ativar análises reais.",
    "simulated": True,
}

_SIMULATED_HEALTH = {
    "score": 0,
    "level": "simulado",
    "highlights": ["API key NVIDIA não configurada — resultado simulado"],
    "alerts": [],
    "simulated": True,
}


def _call_nvidia(prompt: str) -> str:
    """Chama a API NVIDIA NIM e retorna o texto da resposta."""
    resp = httpx.post(
        f"{settings.NVIDIA_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.NVIDIA_API_KEY}",
            "Accept": "application/json",
        },
        json={
            "model": settings.NVIDIA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 3000,  # folga p/ o raciocínio do modelo antes do JSON
            "temperature": 0.2,
            "top_p": 0.9,
            "stream": False,
        },
        timeout=120.0,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _extract_json(text: str) -> dict:
    """Extrai o primeiro bloco JSON da resposta do modelo usando raw_decode para evitar matches parciais."""
    start = text.find("{")
    if start == -1:
        raise ValueError(f"Nenhum JSON encontrado na resposta: {text[:200]}")
    data, _ = json.JSONDecoder().raw_decode(text, start)
    return data


def get_evasion_risk(student, lessons: list, contracts: list) -> dict:
    """
    Calcula o risco de evasão do aluno (0–100) com base em frequência,
    faltas, status financeiro e cobertura contratual.

    Retorna dict com: score, level, factors, recommendation, simulated.
    """
    if not settings.NVIDIA_API_KEY:
        return {**_SIMULATED_RISK, "factors": list(_SIMULATED_RISK["factors"])}

    now = datetime.utcnow()
    cutoff_7d = now - timedelta(days=7)
    cutoff_14d = now - timedelta(days=14)

    completed = sum(1 for l in lessons if l.status.value == "completed")
    no_shows = sum(1 for l in lessons if l.status.value == "no_show")
    cancelled = sum(1 for l in lessons if l.status.value == "cancelled")
    sem_aula_7d = not any(
        l.scheduled_at >= cutoff_7d and l.status.value == "completed" for l in lessons
    )
    sem_aula_14d = not any(
        l.scheduled_at >= cutoff_14d and l.status.value == "completed" for l in lessons
    )
    tem_contrato = any(c.status.value in ("sent", "signed", "active") for c in contracts)
    inadimplente = student.status.value == "defaulter"

    start_str = student.start_date.strftime("%d/%m/%Y") if student.start_date else "não informado"
    freq = student.weekly_frequency or "não informado"
    valor = student.monthly_value
    valor_str = f"R$ {valor:.2f}" if valor else "não informado"

    prompt = f"""Você é especialista em retenção de alunos de artes marciais. Analise os dados e retorne APENAS JSON válido.

Aluno: {student.full_name}
Modalidade: {student.modality.value} | Faixa: {student.belt.value} | Início: {start_str}
Status: {student.status.value} | Mensalidade: {valor_str}
Frequência semanal esperada: {freq}x/semana

Dados das últimas 8 semanas:
- Aulas realizadas: {completed}
- Faltas (no-show): {no_shows}
- Cancelamentos: {cancelled}
- Sem aula nos últimos 7 dias: {"sim" if sem_aula_7d else "não"}
- Sem aula nos últimos 14 dias: {"sim" if sem_aula_14d else "não"}
- Tem contrato ativo/assinado: {"sim" if tem_contrato else "não"}
- Inadimplente: {"sim" if inadimplente else "não"}

Retorne APENAS este JSON (sem texto adicional):
{{"score": <0-100>, "level": "<baixo|médio|alto>", "factors": ["<fator1>", "<fator2>"], "recommendation": "<ação recomendada em 1 frase>"}}

Regras: score 0-30 = baixo, 31-60 = médio, 61-100 = alto."""

    try:
        raw = _call_nvidia(prompt)
        data = _extract_json(raw)
        return {
            "score": int(data.get("score", 0)),
            "level": str(data.get("level", "baixo")),
            "factors": list(data.get("factors", [])),
            "recommendation": str(data.get("recommendation", "")),
            "simulated": False,
        }
    except Exception as exc:
        _log.error("Erro ao calcular risco de evasão via NVIDIA: %s", exc)
        return {**_SIMULATED_RISK.copy(), "factors": [f"Erro na análise: {exc}"], "simulated": True}


def get_health_score(student, lessons: list, notes: list, contracts: list) -> dict:
    """
    Calcula o health score de engajamento do aluno (0–100).

    Retorna dict com: score, level, highlights, alerts, simulated.
    """
    if not settings.NVIDIA_API_KEY:
        return {**_SIMULATED_HEALTH, "highlights": list(_SIMULATED_HEALTH["highlights"]), "alerts": list(_SIMULATED_HEALTH["alerts"])}

    completed = sum(1 for l in lessons if l.status.value == "completed")
    no_shows = sum(1 for l in lessons if l.status.value == "no_show")
    total_lessons = len(lessons)
    taxa_presenca = round((completed / total_lessons * 100) if total_lessons > 0 else 0)
    tem_contrato = any(c.status.value in ("sent", "signed", "active") for c in contracts)
    tem_notas = len(notes) > 0
    inadimplente = student.status.value == "defaulter"
    paused = student.status.value == "paused"
    freq = student.weekly_frequency or "não informado"
    start_str = student.start_date.strftime("%d/%m/%Y") if student.start_date else "não informado"

    prompt = f"""Você é especialista em retenção de alunos de artes marciais. Calcule o health score de engajamento e retorne APENAS JSON válido.

Aluno: {student.full_name}
Modalidade: {student.modality.value} | Faixa: {student.belt.value} | Início: {start_str}
Status: {student.status.value} | Frequência esperada: {freq}x/semana

Últimas 8 semanas:
- Total de aulas: {total_lessons}
- Aulas realizadas: {completed}
- Faltas: {no_shows}
- Taxa de presença: {taxa_presenca}%
- Tem notas pedagógicas: {"sim" if tem_notas else "não"}
- Tem contrato ativo: {"sim" if tem_contrato else "não"}
- Inadimplente: {"sim" if inadimplente else "não"}
- Pausado: {"sim" if paused else "não"}

Retorne APENAS este JSON (sem texto adicional):
{{"score": <0-100>, "level": "<baixo|médio|alto>", "highlights": ["<ponto positivo 1>", "<ponto positivo 2>"], "alerts": ["<alerta 1>"]}}

Regras: score 0-40 = baixo (crítico), 41-70 = médio, 71-100 = alto (saudável)."""

    try:
        raw = _call_nvidia(prompt)
        data = _extract_json(raw)
        return {
            "score": int(data.get("score", 0)),
            "level": str(data.get("level", "baixo")),
            "highlights": list(data.get("highlights", [])),
            "alerts": list(data.get("alerts", [])),
            "simulated": False,
        }
    except Exception as exc:
        _log.error("Erro ao calcular health score via NVIDIA: %s", exc)
        return {**_SIMULATED_HEALTH.copy(), "alerts": [f"Erro na análise: {exc}"], "simulated": True}
