/**
 * Shared mutable session signals connecting InterviewSession (mic / TTS /
 * question timing) with useProctoring (camera), which live in sibling
 * components. Kept as a tiny module singleton so neither hook needs to own
 * the other's state.
 */

export interface InterviewSignalState {
  questionAskedAt: number | null;
  micSpeechActive: boolean;
  ttsSpeaking: boolean;
}

export const interviewSignals: InterviewSignalState = {
  questionAskedAt: null,
  micSpeechActive: false,
  ttsSpeaking: false,
};

export function markQuestionAsked(at: number = Date.now()): void {
  interviewSignals.questionAskedAt = at;
}

export function secondsSinceQuestion(now: number = Date.now()): number | null {
  if (interviewSignals.questionAskedAt == null) return null;
  return Math.max(0, (now - interviewSignals.questionAskedAt) / 1000);
}

export function setMicSpeechActive(active: boolean): void {
  interviewSignals.micSpeechActive = active;
}

export function setTtsSpeaking(speaking: boolean): void {
  interviewSignals.ttsSpeaking = speaking;
}

export function resetInterviewSignals(): void {
  interviewSignals.questionAskedAt = null;
  interviewSignals.micSpeechActive = false;
  interviewSignals.ttsSpeaking = false;
}
