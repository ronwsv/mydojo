import { api } from '$lib/api/client';

export interface OnboardingStepsResponse {
  completed_steps: string[] | null;
}

export const ONBOARDING_STEPS = [
  'school_data',
  'asaas',
  'first_student',
  'first_contract',
  'first_invoice',
] as const;

export type OnboardingStep = typeof ONBOARDING_STEPS[number];

export function getOnboardingSteps(): Promise<OnboardingStepsResponse> {
  return api.get<OnboardingStepsResponse>('/api/v1/tenants/me/onboarding');
}

export function saveOnboardingSteps(completed_steps: string[]): Promise<OnboardingStepsResponse> {
  return api.patch<OnboardingStepsResponse>('/api/v1/tenants/me/onboarding', { completed_steps });
}
