// 검수 화면 입력값을 /evaluate 요청으로 바꾸는 함수와 선택지. 화면과 분리해 테스트한다.
import type { Course, EvaluateRequest } from '../types/api';
import type { DraftState } from './draftContext';

/** 서버가 졸업요건 데이터를 가진 입학년도(MVP). 다른 값은 서버가 UNSUPPORTED_ADMISSION_YEAR로 답한다 */
export const SUPPORTED_ADMISSION_YEARS: readonly number[] = [2024];

const FIRST_ADMISSION_YEAR = 2015;

/** 입학년도 선택지(최근 연도부터). PDF에서 읽은 값이 범위 밖이어도 목록에 넣는다 */
export function admissionYearOptions(
  parsed: number | null,
  currentYear = new Date().getFullYear(),
): number[] {
  const years = new Set<number>();
  for (let year = currentYear; year >= FIRST_ADMISSION_YEAR; year -= 1) years.add(year);
  if (parsed !== null) years.add(parsed);
  return [...years].sort((a, b) => b - a);
}

/** 판정 전에 비어 있는 입력 항목 이름 */
export function missingInputs(draft: DraftState, courses: Course[]): string[] {
  const missing: string[] = [];
  if (courses.length === 0) missing.push('이수과목');
  if (draft.admissionYear === null) missing.push('입학년도');
  if (draft.program === '') missing.push('프로그램');
  if (draft.subMajor === '') missing.push('세부전공');
  if (draft.thesisPassed === null) missing.push("졸업논문(작품) '가' 판정");
  if (draft.topcitTaken === null) missing.push('TOPCIT 응시 여부');
  return missing;
}

/** 입력이 모두 있으면 /evaluate 요청을, 하나라도 비었으면 null을 돌려준다 */
export function buildEvaluateRequest(draft: DraftState, courses: Course[]): EvaluateRequest | null {
  if (
    courses.length === 0 ||
    draft.admissionYear === null ||
    draft.program === '' ||
    draft.subMajor === '' ||
    draft.thesisPassed === null ||
    draft.topcitTaken === null
  ) {
    return null;
  }
  return {
    admission_year: draft.admissionYear,
    program: draft.program,
    sub_major: draft.subMajor,
    thesis_passed: draft.thesisPassed,
    topcit_taken: draft.topcitTaken,
    courses: courses.map((course) => ({ ...course })),
  };
}

/** 과목 편집에서 고르는 성적. KLAS 표기와 같은 문자열을 보낸다 */
export const GRADE_OPTIONS: readonly string[] = [
  'A+',
  'A0',
  'B+',
  'B0',
  'C+',
  'C0',
  'D+',
  'D0',
  'F',
  'P',
  'NP',
];

/** 성적 선택지. PDF에서 읽은 값(예: C+(삭제))이 목록에 없으면 지우지 않도록 맨 앞에 넣는다 */
export function gradeOptionsFor(current: string): string[] {
  const value = current.trim();
  if (!value || GRADE_OPTIONS.includes(value)) return [...GRADE_OPTIONS];
  return [value, ...GRADE_OPTIONS];
}
