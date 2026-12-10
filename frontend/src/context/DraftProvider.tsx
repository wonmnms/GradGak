import { useCallback, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import type { Course, EvaluationResult, TranscriptParseResponse } from '../types/api';
import { DraftContext, emptyDraft } from './draftContext';
import type { DraftContextValue, DraftState } from './draftContext';

// 개인정보를 포함할 수 있는 이수내역과 판정 결과는 페이지가 열린 동안 메모리에만 유지합니다.
export function DraftProvider({ children }: { children: ReactNode }) {
  const [draft, setDraft] = useState<DraftState>(emptyDraft);
  const [transcript, setTranscript] = useState<TranscriptParseResponse | null>(null);
  const [outcome, setOutcome] = useState<{
    result: EvaluationResult;
    simulation: EvaluationResult | null;
  } | null>(null);
  const result = outcome?.result ?? null;
  const simulation = outcome?.simulation ?? null;

  const setResult = useCallback(
    (value: EvaluationResult | null, nextSimulation: EvaluationResult | null = null) => {
      setOutcome(value ? { result: value, simulation: nextSimulation } : null);
    },
    [],
  );

  const setDraftField = useCallback(
    <K extends keyof DraftState>(field: K, value: DraftState[K]) => {
      setDraft((prev) => ({ ...prev, [field]: value }));
      setOutcome(null);
    },
    [],
  );

  const loadTranscript = useCallback((value: TranscriptParseResponse) => {
    setTranscript(value);
    setDraft((prev) => ({ ...prev, admissionYear: value.admission_year }));
    setOutcome(null);
  }, []);

  const setCourses = useCallback((courses: Course[]) => {
    setTranscript((prev) => (prev ? { ...prev, courses } : prev));
    setOutcome(null);
  }, []);

  const resetDraft = useCallback(() => {
    setDraft(emptyDraft);
    setTranscript(null);
    setOutcome(null);
  }, []);

  const value = useMemo<DraftContextValue>(
    () => ({
      draft,
      setDraftField,
      transcript,
      loadTranscript,
      setCourses,
      result,
      simulation,
      setResult,
      resetDraft,
    }),
    [
      draft,
      setDraftField,
      transcript,
      loadTranscript,
      setCourses,
      result,
      simulation,
      setResult,
      resetDraft,
    ],
  );

  return <DraftContext.Provider value={value}>{children}</DraftContext.Provider>;
}
