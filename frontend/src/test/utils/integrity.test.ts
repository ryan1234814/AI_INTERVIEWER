import { describe, it, expect } from 'vitest';
import {
  INTEGRITY_FLAG_TYPES,
  isIntegrityFlagType,
  flagLabelFor,
  flagMessageFor,
  isSuspiciousTabTiming,
  gazeAversionSuspect,
  lipSyncSuspect,
  frameHash,
  isFrozenSequence,
  rmsFromTimeDomain,
  earlyResponseSuspect,
  backgroundVoiceSuspect,
  whisperSuspect,
  TAB_SUSPECT_WINDOW_S,
  GAZE_CONSECUTIVE_NEEDED,
  LIPSYNC_CONSECUTIVE_NEEDED,
  FROZEN_FRAMES_NEEDED,
  EARLY_RESPONSE_MS,
  BACKGROUND_VOICE_MS,
} from '../../utils/integrity';
import {
  interviewSignals,
  markQuestionAsked,
  secondsSinceQuestion,
  setMicSpeechActive,
  setTtsSpeaking,
  resetInterviewSignals,
} from '../../utils/interviewSignals';

describe('integrity flag registry', () => {
  it('covers every required signal family', () => {
    for (const t of [
      'delayed_fluent_response',
      'scripted_answer',
      'answer_reuse',
      'weak_follow_up',
      'suspicious_tab_switch',
      'early_response',
      'background_voice',
      'whisper_detected',
      'gaze_aversion',
      'lip_sync_mismatch',
      'frozen_video',
    ]) {
      expect(INTEGRITY_FLAG_TYPES.has(t)).toBe(true);
      expect(isIntegrityFlagType(t)).toBe(true);
      expect(flagLabelFor(t).length).toBeGreaterThan(0);
      expect(flagMessageFor(t)).toMatch(/Integrity flag/);
    }
  });

  it('rejects unknown types and never treats them as flags', () => {
    expect(isIntegrityFlagType('phone_detected')).toBe(false);
    expect(isIntegrityFlagType('')).toBe(false);
    expect(flagMessageFor('mystery')).toMatch(/Integrity flag/);
  });
});

describe('tab-switch timing', () => {
  it('flags switches inside the suspect window', () => {
    expect(isSuspiciousTabTiming(0)).toBe(true);
    expect(isSuspiciousTabTiming(5)).toBe(true);
    expect(isSuspiciousTabTiming(TAB_SUSPECT_WINDOW_S)).toBe(true);
  });

  it('ignores late switches and missing baselines', () => {
    expect(isSuspiciousTabTiming(TAB_SUSPECT_WINDOW_S + 1)).toBe(false);
    expect(isSuspiciousTabTiming(120)).toBe(false);
    expect(isSuspiciousTabTiming(null)).toBe(false);
    expect(isSuspiciousTabTiming(undefined)).toBe(false);
    expect(isSuspiciousTabTiming(-2)).toBe(false);
    expect(isSuspiciousTabTiming(NaN)).toBe(false);
  });
});

describe('gaze and lip-sync persistence', () => {
  it('gaze aversion needs consecutive distracted checks', () => {
    expect(gazeAversionSuspect(GAZE_CONSECUTIVE_NEEDED - 1)).toBe(false);
    expect(gazeAversionSuspect(GAZE_CONSECUTIVE_NEEDED)).toBe(true);
    expect(gazeAversionSuspect(0)).toBe(false);
  });

  it('lip-sync mismatch needs voice-without-face persistence', () => {
    expect(lipSyncSuspect(LIPSYNC_CONSECUTIVE_NEEDED - 1)).toBe(false);
    expect(lipSyncSuspect(LIPSYNC_CONSECUTIVE_NEEDED)).toBe(true);
  });
});

describe('frozen video detection', () => {
  it('hashes identical pixel buffers identically', () => {
    const a = new Uint8ClampedArray([10, 20, 30, 255, 10, 20, 30, 255]);
    const b = new Uint8ClampedArray([10, 20, 30, 255, 10, 20, 30, 255]);
    const c = new Uint8ClampedArray([10, 20, 31, 255, 10, 20, 30, 255]);
    expect(frameHash(a)).toBe(frameHash(b));
    expect(frameHash(a)).not.toBe(frameHash(c));
    expect(frameHash(a)).toMatch(/^[0-9a-f]{8}$/);
  });

  it('detects a run of identical frames only at the threshold', () => {
    const frozen = Array(FROZEN_FRAMES_NEEDED).fill('abcd1234');
    expect(isFrozenSequence(frozen)).toBe(true);
    expect(isFrozenSequence(frozen.slice(0, -1))).toBe(false);
    const live = [...frozen.slice(1), 'ffff0000'];
    expect(isFrozenSequence(live)).toBe(false);
    expect(isFrozenSequence([])).toBe(false);
  });
});

describe('audio energy heuristics', () => {
  it('computes RMS from byte time-domain data', () => {
    const silence = new Uint8Array(128).fill(128);
    expect(rmsFromTimeDomain(silence)).toBe(0);
    const loud = new Uint8Array(128).fill(255);
    expect(rmsFromTimeDomain(loud)).toBeCloseTo(127 / 128, 5);
    expect(rmsFromTimeDomain(new Uint8Array(0))).toBe(0);
  });

  it('early response needs sustained overlap with TTS', () => {
    expect(earlyResponseSuspect(EARLY_RESPONSE_MS - 1)).toBe(false);
    expect(earlyResponseSuspect(EARLY_RESPONSE_MS)).toBe(true);
    expect(earlyResponseSuspect(EARLY_RESPONSE_MS + 400)).toBe(true);
  });

  it('background voice requires energy without transcribed speech', () => {
    expect(backgroundVoiceSuspect(BACKGROUND_VOICE_MS, false)).toBe(true);
    expect(backgroundVoiceSuspect(BACKGROUND_VOICE_MS, true)).toBe(false);
    expect(backgroundVoiceSuspect(BACKGROUND_VOICE_MS - 1, false)).toBe(false);
  });

  it('whisper detection needs words plus mostly low-energy frames', () => {
    expect(whisperSuspect(9, 10, 20)).toBe(true);
    expect(whisperSuspect(5, 10, 20)).toBe(false);
    expect(whisperSuspect(10, 10, 3)).toBe(false);
    expect(whisperSuspect(0, 0, 20)).toBe(false);
  });
});

describe('shared interview signals', () => {
  it('tracks question timing for tab-switch correlation', () => {
    resetInterviewSignals();
    expect(secondsSinceQuestion()).toBeNull();
    markQuestionAsked(1_000_000);
    expect(secondsSinceQuestion(1_005_000)).toBeCloseTo(5);
    expect(secondsSinceQuestion(999_000)).toBe(0);
  });

  it('tracks mic and TTS activity and resets cleanly', () => {
    setMicSpeechActive(true);
    setTtsSpeaking(true);
    expect(interviewSignals.micSpeechActive).toBe(true);
    expect(interviewSignals.ttsSpeaking).toBe(true);
    resetInterviewSignals();
    expect(interviewSignals.micSpeechActive).toBe(false);
    expect(interviewSignals.ttsSpeaking).toBe(false);
    expect(interviewSignals.questionAskedAt).toBeNull();
  });
});
