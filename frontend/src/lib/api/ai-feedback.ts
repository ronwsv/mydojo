import { api } from './client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export interface LessonFeedbackResponse {
  lesson_id: number;
  student_id: number;
  feedback: string;
  saved_note_id: number | null;
  model_used: string;
  simulated: boolean;
}

export interface ProgressSummaryResponse {
  student_id: number;
  summary: string;
  notes_analyzed: number;
  period_label: string;
  saved_note_id: number | null;
  model_used: string;
  simulated: boolean;
}

export interface NextLessonSuggestionResponse {
  student_id: number;
  suggestion: string;
  model_used: string;
  simulated: boolean;
}

export interface EvasionRiskResponse {
  student_id: number;
  score: number;
  level: 'baixo' | 'médio' | 'alto' | 'simulado';
  factors: string[];
  recommendation: string;
  model_used: string;
  simulated: boolean;
}

export interface HealthScoreResponse {
  student_id: number;
  score: number;
  level: 'baixo' | 'médio' | 'alto' | 'simulado';
  highlights: string[];
  alerts: string[];
  model_used: string;
  simulated: boolean;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export const generateLessonFeedback = (lessonId: number, saveAsNote = false) =>
  api.post<LessonFeedbackResponse>(`/api/v1/ai/lessons/${lessonId}/feedback`, { save_as_note: saveAsNote });

export const generateProgressSummary = (studentId: number, lastNNotes = 10, saveAsNote = false) =>
  api.post<ProgressSummaryResponse>(`/api/v1/ai/students/${studentId}/progress-summary`, {
    last_n_notes: lastNNotes,
    save_as_note: saveAsNote,
  });

export const generateNextLessonSuggestion = (studentId: number) =>
  api.post<NextLessonSuggestionResponse>(`/api/v1/ai/students/${studentId}/next-lesson`);

export const getEvasionRisk = (studentId: number) =>
  api.post<EvasionRiskResponse>(`/api/v1/ai/students/${studentId}/evasion-risk`);

export const getHealthScore = (studentId: number) =>
  api.post<HealthScoreResponse>(`/api/v1/ai/students/${studentId}/health-score`);
