"""
Módulo 11 — IA para Feedbacks Pós-Aula

Usa a API da Anthropic (Claude) para:
  1. Gerar feedback estruturado para o aluno com base nas notas do professor
  2. Gerar resumo de progresso do aluno com base no histórico de notas
  3. Sugerir tópicos e atividades para a próxima aula

Design:
  - AIFeedbackService é stateless; @property lê a chave no momento do uso
  - Se ANTHROPIC_API_KEY estiver vazia, retorna conteúdo simulado (dev/staging)
  - Nunca lança exceção para o chamador — retorna (str | None, Optional[str])
  - Prompts sempre em português do Brasil
  - Modelo configurável via settings.AI_MODEL (padrão: claude-haiku-4-5-20251001)
"""

import logging
from datetime import date
from typing import Optional, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

def _prompt_lesson_feedback(
    student_name: str,
    language: str,
    level: str,
    lesson_date: str,
    lesson_type: str,
    teacher_notes: str,
) -> str:
    return f"""Você é um assistente pedagógico especializado em ensino de idiomas.

Com base nas anotações do professor sobre a aula, gere um **feedback estruturado e personalizado** para o aluno. O tom deve ser encorajador, específico e motivador.

**Perfil do aluno:**
- Nome: {student_name}
- Idioma: {language}
- Nível atual: {level}

**Dados da aula ({lesson_date} — {lesson_type}):**
{teacher_notes}

**Gere o feedback com exatamente estas 4 seções:**

### 🌟 Pontos positivos
(O que o aluno fez bem nesta aula — seja específico)

### 📈 Áreas de desenvolvimento
(O que pode melhorar — com sugestão concreta de como trabalhar cada ponto)

### 📚 Tarefa para casa
(1 ou 2 atividades práticas para reforçar o que foi trabalhado na aula)

### 💪 Mensagem de encorajamento
(Uma mensagem curta e personalizada para motivar o aluno a continuar)

Escreva em português do Brasil. Seja objetivo e evite textos muito longos."""


def _prompt_progress_summary(
    student_name: str,
    language: str,
    level_start: str,
    level_current: str,
    notes_text: str,
    period_label: str,
) -> str:
    return f"""Você é um assistente pedagógico especializado em ensino de idiomas.

Com base no histórico de anotações das aulas, gere um **resumo narrativo do progresso do aluno** que possa ser compartilhado com o próprio aluno ou usado pelo professor para referência.

**Perfil do aluno:**
- Nome: {student_name}
- Idioma: {language}
- Nível inicial (no período): {level_start}
- Nível atual: {level_current}
- Período analisado: {period_label}

**Anotações das aulas (mais recentes primeiro):**
{notes_text}

**Gere o resumo com exatamente estas 3 seções:**

### 📊 Visão geral do período
(Síntese do progresso geral, padrões observados, evolução de nível se houver)

### ✅ Competências desenvolvidas
(Liste as habilidades e tópicos que o aluno demonstrou progresso — gramática, vocabulário, pronúncia, fluência, etc.)

### 🎯 Próximos objetivos recomendados
(2 a 3 objetivos específicos para as próximas semanas, alinhados com o nível atual)

Escreva em português do Brasil. Seja analítico mas acessível."""


def _prompt_next_lesson(
    student_name: str,
    language: str,
    level: str,
    interests: Optional[str],
    recent_notes: str,
    preferred_schedule: Optional[str],
) -> str:
    interests_line = f"\n- Interesses: {interests}" if interests else ""
    schedule_line = f"\n- Preferência de horário/formato: {preferred_schedule}" if preferred_schedule else ""
    return f"""Você é um assistente pedagógico especializado em ensino de idiomas.

Sugira um **plano para a próxima aula** com base no perfil do aluno e nas aulas recentes.

**Perfil do aluno:**
- Nome: {student_name}
- Idioma: {language}
- Nível atual: {level}{interests_line}{schedule_line}

**Anotações das últimas aulas:**
{recent_notes}

**Gere o plano com exatamente estas 3 seções:**

### 🎯 Objetivo principal da aula
(Um objetivo claro e mensurável para a próxima sessão)

### 📋 Roteiro sugerido
(Sequência de atividades com tempo estimado para cada uma — total ~60 minutos)

### 🔧 Materiais e recursos
(Materiais específicos, sites, exercícios ou recursos recomendados para esta aula)

Escreva em português do Brasil. Seja prático e específico."""


# ---------------------------------------------------------------------------
# Serviço
# ---------------------------------------------------------------------------

class AIFeedbackService:
    """
    Cliente Claude stateless para geração de conteúdo pedagógico.
    Instancie uma vez como singleton.
    """

    @property
    def _api_key(self) -> str:
        return settings.ANTHROPIC_API_KEY

    @property
    def _model(self) -> str:
        return settings.AI_MODEL or "claude-haiku-4-5-20251001"

    def _generate(self, prompt: str, max_tokens: int = 1024) -> Tuple[Optional[str], Optional[str]]:
        """
        Chama a API da Anthropic.
        Retorna (texto_gerado, None) em sucesso ou (None, "erro") em falha.
        Se a chave estiver vazia, retorna conteúdo simulado para dev.
        """
        if not self._api_key:
            logger.info("ANTHROPIC_API_KEY não configurada — retornando conteúdo simulado.")
            return self._mock_response(prompt), None

        try:
            import anthropic  # import tardio — evita falha de import se não instalado
            client = anthropic.Anthropic(api_key=self._api_key)
            message = client.messages.create(
                model=self._model,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
            )
            text = message.content[0].text
            logger.info("IA gerou %d caracteres (modelo=%s)", len(text), self._model)
            return text, None
        except ImportError:
            error = "Biblioteca 'anthropic' não instalada. Execute: pip install anthropic"
            logger.error(error)
            return None, error
        except Exception as exc:
            error = str(exc)
            logger.error("Erro na API Anthropic: %s", error)
            return None, error

    def _mock_response(self, prompt: str) -> str:
        """Resposta simulada para ambientes sem chave da API."""
        if "feedback" in prompt.lower() or "pontos positivos" in prompt.lower():
            return (
                "### 🌟 Pontos positivos\n"
                "Ótima participação e engajamento durante a aula. "
                "Demonstrou evolução na pronúncia e no uso do vocabulário trabalhado.\n\n"
                "### 📈 Áreas de desenvolvimento\n"
                "Continuar praticando a conjugação de verbos no passado. "
                "Sugestão: dedicar 10 minutos diários a exercícios de conjugação.\n\n"
                "### 📚 Tarefa para casa\n"
                "1. Assistir a um episódio de série no idioma estudado com legendas.\n"
                "2. Escrever um parágrafo sobre o seu dia usando o vocabulário da aula.\n\n"
                "### 💪 Mensagem de encorajamento\n"
                "Você está evoluindo muito! Continue assim e logo estará conversando com total confiança. 🚀\n\n"
                "*(Conteúdo simulado — configure ANTHROPIC_API_KEY para IA real)*"
            )
        if "progresso" in prompt.lower() or "visão geral" in prompt.lower():
            return (
                "### 📊 Visão geral do período\n"
                "O aluno demonstrou progresso consistente ao longo do período analisado.\n\n"
                "### ✅ Competências desenvolvidas\n"
                "- Vocabulário cotidiano e profissional\n"
                "- Compreensão auditiva em conversas no ritmo natural\n"
                "- Produção oral em situações práticas\n\n"
                "### 🎯 Próximos objetivos recomendados\n"
                "1. Trabalhar estruturas gramaticais de nível intermediário\n"
                "2. Expandir vocabulário temático (negócios/viagens)\n"
                "3. Praticar escrita formal\n\n"
                "*(Conteúdo simulado — configure ANTHROPIC_API_KEY para IA real)*"
            )
        return (
            "### 🎯 Objetivo principal da aula\n"
            "Consolidar o vocabulário da última aula em situações de comunicação real.\n\n"
            "### 📋 Roteiro sugerido\n"
            "- 10 min: revisão da aula anterior\n"
            "- 20 min: prática de conversação guiada\n"
            "- 20 min: exercício de leitura e compreensão\n"
            "- 10 min: introdução do novo tópico\n\n"
            "### 🔧 Materiais e recursos\n"
            "- Exercícios de vocabulário temático\n"
            "- Texto de leitura no nível do aluno\n\n"
            "*(Conteúdo simulado — configure ANTHROPIC_API_KEY para IA real)*"
        )

    # ------------------------------------------------------------------ #
    # Métodos públicos                                                      #
    # ------------------------------------------------------------------ #

    def generate_lesson_feedback(
        self,
        student_name: str,
        language: str,
        level: str,
        lesson_date: date,
        lesson_type: str,
        teacher_notes: str,
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Gera feedback estruturado para o aluno com base nas notas do professor.
        Retorna (texto_markdown, None) ou (None, erro).
        """
        prompt = _prompt_lesson_feedback(
            student_name=student_name,
            language=language,
            level=level,
            lesson_date=lesson_date.strftime("%d/%m/%Y"),
            lesson_type=lesson_type,
            teacher_notes=teacher_notes,
        )
        return self._generate(prompt, max_tokens=1200)

    def generate_progress_summary(
        self,
        student_name: str,
        language: str,
        level_start: str,
        level_current: str,
        notes: list[dict],   # [{"date": date, "content": str, "tags": str | None}]
        period_label: str,
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Gera resumo narrativo do progresso do aluno com base nas notas das aulas.
        """
        notes_text = "\n\n".join(
            f"[{n['date'].strftime('%d/%m/%Y')}]{' (' + n['tags'] + ')' if n.get('tags') else ''}\n{n['content']}"
            for n in notes
        ) or "Nenhuma anotação disponível no período."

        prompt = _prompt_progress_summary(
            student_name=student_name,
            language=language,
            level_start=level_start,
            level_current=level_current,
            notes_text=notes_text,
            period_label=period_label,
        )
        return self._generate(prompt, max_tokens=1000)

    def suggest_next_lesson(
        self,
        student_name: str,
        language: str,
        level: str,
        interests: Optional[str],
        preferred_schedule: Optional[str],
        recent_notes: list[dict],
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Sugere tópicos e roteiro para a próxima aula com base no perfil e histórico.
        """
        notes_text = "\n\n".join(
            f"[{n['date'].strftime('%d/%m/%Y')}]\n{n['content']}"
            for n in recent_notes
        ) or "Sem anotações recentes."

        prompt = _prompt_next_lesson(
            student_name=student_name,
            language=language,
            level=level,
            interests=interests,
            preferred_schedule=preferred_schedule,
            recent_notes=notes_text,
        )
        return self._generate(prompt, max_tokens=800)


# Singleton
ai_feedback_service = AIFeedbackService()
