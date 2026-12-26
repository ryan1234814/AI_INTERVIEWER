/**
 * Pure integrity-signal helpers — no DOM, no side effects.
 * Covered by vitest suite `src/test/utils/integrity.test.ts`.
 *
 * These flags are soft review signals: they surface live warnings and are
 * logged for the report, but never count toward the hard-warning auto-close
 * policy in `utils/proctoring.ts`.
 */

export type IntegrityFlagType =
  | 'delayed_fluent_response'
  | 'scripted_answer'
  | 'overly_polished_answer'
  | 'answer_reuse'
  | 'weak_follow_up'
  | 'suspicious_tab_switch'
  | 'early_response'
  | 'background_voice'
  | 'whisper_detected'
  | 'gaze_aversion'
  | 'lip_sync_mismatch'
  | 'frozen_video';

export const INTEGRITY_FLAG_TYPES: ReadonlySet<string> = new Set<IntegrityFlagType>([
  'delayed_fluent_response',
  'scripted_answer',
  'overly_polished_answer',
  'answer_reuse',
  'weak_follow_up',
  'suspicious_tab_switch',
  'early_response',
  'background_voice',
  'whisper_detected',
  'gaze_aversion',
  'lip_sync_mismatch',
  'frozen_video',
]);

export function isIntegrityFlagType(type: string): boolean {
  return INTEGRITY_FLAG_TYPES.has(String(type || '').trim().toLowerCase());
}

export const FLAG_LABELS: Record<IntegrityFlagType, string> = {
  delayed_fluent_response: 'Delayed fluent answer',
  scripted_answer: 'Scripted / templated speech',
  overly_polished_answer: 'Overly polished answer',
  answer_reuse: 'Answer reuse',
  weak_follow_up: 'Weak follow-up',
  suspicious_tab_switch: 'Tab switch right after question',
  early_response: 'Answer before question ended',
  background_voice: 'Background voice',
  whisper_detected: 'Whisper-level audio',
  gaze_aversion: 'Sustained gaze aversion',
  lip_sync_mismatch: 'Lip-sync / identity anomaly',
  frozen_video: 'Frozen camera feed',
};

export const FLAG_MESSAGES: Record<IntegrityFlagType, string> = {
  delayed_fluent_response:
    'Integrity flag: a long pause before an unusually fluent answer was detected. Please answer directly, without external assistance.',
  scripted_answer:
    'Integrity flag: your answer sounds scripted or read from generated text. Please respond in your own words.',
  overly_polished_answer:
    'Review signal: this answer was unusually polished. Please explain the same idea naturally in your own words.',
  answer_reuse:
    'Integrity flag: this answer closely repeats an earlier one. Please address the specific question asked.',
  weak_follow_up:
    'Integrity flag: the follow-up probe was much weaker than your initial answer. Please explain the trade-offs yourself.',
  suspicious_tab_switch:
    'Integrity flag: you left the interview tab right after a question was asked. Please stay on the tab and answer from memory.',
  early_response:
    'Integrity flag: speech was detected before the question finished playing. Please wait for the full question.',
  background_voice:
    'Integrity flag: background voice activity was detected. Please make sure you are alone and no coaching audio is playing.',
  whisper_detected:
    'Integrity flag: whisper-level audio was detected. Please speak at a normal volume into the microphone.',
  gaze_aversion:
    'Integrity flag: sustained gaze aversion detected. Please keep your eyes on the screen while answering.',
  lip_sync_mismatch:
    'Integrity flag: your voice was detected without a visible face. Please stay in frame while speaking.',
  frozen_video:
    'Integrity flag: the camera feed appears frozen or static. Please make sure a live camera is being used.',
};

export function flagLabelFor(type: string): string {
  return FLAG_LABELS[type as IntegrityFlagType] || String(type || '').replace(/_/g, ' ');
}

export function flagMessageFor(type: string): string {
  return (
    FLAG_MESSAGES[type as IntegrityFlagType] ||
    'Integrity flag: suspicious behaviour was detected. Please continue the interview unassisted.'
  );
}

export const TAB_SUSPECT_WINDOW_S = 20;

export function isSuspiciousTabTiming(
  secondsSinceQuestion: number | null | undefined,
  windowS = TAB_SUSPECT_WINDOW_S,
): boolean {
  if (secondsSinceQuestion == null || !Number.isFinite(secondsSinceQuestion)) return false;
  return secondsSinceQuestion >= 0 && secondsSinceQuestion <= windowS;
}

export const GAZE_CONSECUTIVE_NEEDED = 8;

export function gazeAversionSuspect(
  consecutiveDistracted: number,
  needed = GAZE_CONSECUTIVE_NEEDED,
): boolean {
  return Number.isFinite(consecutiveDistracted) && consecutiveDistracted >= needed;
}

export const LIPSYNC_CONSECUTIVE_NEEDED = 4;

export function lipSyncSuspect(
  consecutiveNoFaceWhileSpeaking: number,
  needed = LIPSYNC_CONSECUTIVE_NEEDED,
): boolean {
  return (
    Number.isFinite(consecutiveNoFaceWhileSpeaking) &&
    consecutiveNoFaceWhileSpeaking >= needed
  );
}

export const FROZEN_FRAMES_NEEDED = 10;

/** FNV-1a 32-bit hash of raw pixel bytes — cheap exact-frame fingerprint. */
export function frameHash(pixels: ArrayLike<number>): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < pixels.length; i += 1) {
    h ^= pixels[i] & 0xff;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, '0');
}

export function isFrozenSequence(
  hashes: readonly string[],
  needed = FROZEN_FRAMES_NEEDED,
): boolean {
  if (!Array.isArray(hashes) || hashes.length < needed || needed <= 0) return false;
  const last = hashes[hashes.length - 1];
  if (!last) return false;
  for (let i = hashes.length - needed; i < hashes.length; i += 1) {
    if (hashes[i] !== last) return false;
  }
  return true;
}

export const AUDIO_POLL_MS = 200;
export const SPEECH_RMS_THRESHOLD = 0.02;
export const WHISPER_RMS_THRESHOLD = 0.008;
export const EARLY_RESPONSE_MS = 600;
export const BACKGROUND_VOICE_MS = 1500;

/** RMS of byte time-domain data (0-255, silence at 128), normalised to [0, 1]. */
export function rmsFromTimeDomain(data: ArrayLike<number>): number {
  if (!data || data.length === 0) return 0;
  let sum = 0;
  for (let i = 0; i < data.length; i += 1) {
    const v = (data[i] - 128) / 128;
    sum += v * v;
  }
  return Math.sqrt(sum / data.length);
}

export function earlyResponseSuspect(
  overlapMs: number,
  thresholdMs = EARLY_RESPONSE_MS,
): boolean {
  return Number.isFinite(overlapMs) && overlapMs >= thresholdMs;
}

export function backgroundVoiceSuspect(
  activeMs: number,
  speechDetected: boolean,
  thresholdMs = BACKGROUND_VOICE_MS,
): boolean {
  return !speechDetected && Number.isFinite(activeMs) && activeMs >= thresholdMs;
}

export function whisperSuspect(
  lowEnergyFrames: number,
  totalFrames: number,
  wordCount: number,
  minWords = 8,
  ratio = 0.8,
): boolean {
  if (!Number.isFinite(totalFrames) || totalFrames <= 0) return false;
  if (!Number.isFinite(wordCount) || wordCount < minWords) return false;
  return lowEnergyFrames / totalFrames >= ratio;
}
