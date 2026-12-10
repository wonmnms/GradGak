import { createContext } from 'react';
import type {
  Course,
  EvaluationResult,
  Program,
  SubMajor,
  TranscriptParseResponse,
} from '../types/api';

/** 검수 화면에서 사용자가 직접 고르는 판정 입력값. 선택 전은 '' 또는 null */
export interface DraftState {
  admissionYear: number | null;
  program: Program | '';
  subMajor: SubMajor | '';
  thesisPassed: boolean | null;
  topcitTaken: boolean | null;
}

export interface DraftContextValue {
  draft: DraftState;
  setDraftField: <K extends keyof DraftState>(field: K, value: DraftState[K]) => void;
  /** 업로드로 받은 파싱 결과. 검수 화면에서 courses를 수정한다 */
  transcript: TranscriptParseResponse | null;
  /** 새 PDF 파싱 결과를 넣는다. 입학년도는 파싱 값으로 다시 채운다 */
  loadTranscript: (value: TranscriptParseResponse) => void;
  setCourses: (courses: Course[]) => void;
  /** 마지막 /evaluate 응답(현재 이수 상태). 입력이 바뀌면 지워서 이전 결과를 보여 주지 않는다 */
  result: EvaluationResult | null;
  /** 수강 예정 과목을 이수한 것으로 본 시뮬레이션 결과. 수강 예정 과목이 없었으면 null */
  simulation: EvaluationResult | null;
  /** 판정 결과를 저장한다. simulation을 생략하면 시뮬레이션 결과는 지운다 */
  setResult: (value: EvaluationResult | null, simulation?: EvaluationResult | null) => void;
  resetDraft: () => void;
}

// 입학 시 전원 공학프로그램이 기본값이다(일반 전환은 예외적인 경우).
export const emptyDraft: DraftState = {
  admissionYear: null,
  program: 'engineering',
  subMajor: '',
  thesisPassed: null,
  topcitTaken: null,
};

export const DraftContext = createContext<DraftContextValue | null>(null);
