import type { Course } from '../../types/api';
import {
  BONUS_CREDITS,
  BONUS_GPA_THRESHOLD,
  MAX_CREDITS_PER_SEMESTER,
  STANDARD_SEMESTERS,
} from './progress.constants.ts';
import type { EvaluationResult, ProgramResult } from './result.types';
import { collectRemaining, getResultSummary } from './results.presentation.ts';

type TermRow = Pick<Course, 'year' | 'term' | 'grade'>;

export interface SemesterCount {
  /** 성적이 하나라도 있는 정규(1·2학기) 학기 수 */
  completedSemesters: number;
  /** 성적이 모두 빈 정규 학기 수(수강 중이거나 수강 예정) */
  plannedSemesters: number;
}

/**
 * 정규 학기 수를 센다. 여름·겨울학기 행은 학기로 세지 않는다(학점은 서버가 이미 합산).
 * 성적이 있으면 'C+(삭제)'처럼 삭제 표시가 붙은 성적도 그 학기를 다닌 것으로 본다.
 */
export function countSemesters(courses: readonly TermRow[]): SemesterCount {
  const graded = new Set<string>();
  const blankOnly = new Set<string>();
  for (const course of courses) {
    if (course.term !== '1' && course.term !== '2') continue;
    const key = course.year + '-' + course.term;
    if (course.grade?.trim()) graded.add(key);
    else blankOnly.add(key);
  }
  return {
    completedSemesters: graded.size,
    plannedSemesters: [...blankOnly].filter((key) => !graded.has(key)).length,
  };
}

export interface ProgressSummary extends SemesterCount {
  remainingSemesters: number;
  /** 평균 속도 기준이 된 프로그램의 총 졸업학점(요구 학점) */
  requiredTotal: number;
  earnedTotal: number;
  /** 요구 학점 / 8 * 이수 학기 수 */
  averagePaceCredits: number;
  /** 총학점 부족분(0 이상). 공학 선택자는 두 프로그램 중 큰 값 */
  shortage: number;
  /** 남은 학기 동안 학기당 필요한 학점. 부족분이 없거나 남은 학기가 없으면 null */
  neededPerSemester: number | null;
  /** 남은 정규 학기를 기본 최대 학점으로 채웠을 때 얻는 학점 */
  maxCoverable: number;
  /** 필요 학점이 기본 최대 학점을 넘는지 */
  exceedsMax: boolean;
}

/** 총학점 부족분이 가장 큰 프로그램. 학점을 판정하지 못했으면(null) 건너뛴다 */
function largestShortage(result: EvaluationResult): ProgramResult | null {
  let picked: ProgramResult | null = null;
  for (const program of result.program_results) {
    const { required, earned, remaining } = program.total;
    if (required === null || earned === null || remaining === null) continue;
    if (picked === null || remaining > (picked.total.remaining ?? 0)) picked = program;
  }
  return picked;
}

/** 필요 학점·남은 학기 계산. 이수 학기가 0이거나 총학점을 판정하지 못하면 null */
export function summarizeProgress(
  result: EvaluationResult,
  courses: readonly TermRow[],
): ProgressSummary | null {
  const count = countSemesters(courses);
  const program = largestShortage(result);
  if (count.completedSemesters <= 0 || program === null) return null;
  const required = program.total.required ?? 0;
  const earned = program.total.earned ?? 0;
  const shortage = Math.max(program.total.remaining ?? 0, 0);
  const remainingSemesters = Math.max(STANDARD_SEMESTERS - count.completedSemesters, 0);
  const neededPerSemester =
    remainingSemesters > 0 && shortage > 0 ? Math.ceil(shortage / remainingSemesters) : null;
  return {
    ...count,
    remainingSemesters,
    requiredTotal: required,
    earnedTotal: earned,
    averagePaceCredits: Math.round((required / STANDARD_SEMESTERS) * count.completedSemesters),
    shortage,
    neededPerSemester,
    maxCoverable: MAX_CREDITS_PER_SEMESTER * remainingSemesters,
    exceedsMax: neededPerSemester !== null && neededPerSemester > MAX_CREDITS_PER_SEMESTER,
  };
}

/** 학기당 필요 학점 표시 문구. 기본 최대를 넘으면 사실만 풀어 쓴다(판단 표현 없음) */
export function neededLabel(summary: ProgressSummary): string {
  if (summary.remainingSemesters === 0) return '남은 정규 학기 없음';
  if (summary.neededPerSemester === null) return '부족 학점 없음';
  const need = `학기당 ${summary.neededPerSemester}학점 필요`;
  if (!summary.exceedsMax) return `${need} (학기당 최대 ${MAX_CREDITS_PER_SEMESTER}학점)`;
  return (
    `${need}. 남은 정규 ${summary.remainingSemesters}학기를 학기당 최대 ` +
    `${MAX_CREDITS_PER_SEMESTER}학점으로 채워도 ${summary.maxCoverable}학점이라, ` +
    '계절학기, 추가 신청(직전 학기 평점 3.5 이상) 또는 초과 학기가 필요합니다'
  );
}

/** 평균 속도와의 차이를 부호와 함께: +5, -3, 0 */
export function signedCredits(value: number): string {
  return value > 0 ? '+' + value : String(value);
}

/** 화면 맨 아래 참고 문구 */
export const PROGRESS_CAPTION =
  '정규 8학기 기준 참고값입니다. 계절학기·휴학·초과학기는 반영하지 않았습니다. ' +
  `직전 학기 평점 ${BONUS_GPA_THRESHOLD.toFixed(1)} 이상이면 ${BONUS_CREDITS}학점을 더 신청할 수 있습니다.`;

export interface HeroHeadline {
  label: string;
  /** 제목 아래 한 줄. 진행도 제목일 때만 있다 */
  caption: string | null;
  /** true면 빨간 미충족 스타일 대신 중립 스타일을 쓴다 */
  progress: boolean;
}

/**
 * 결과 맨 위 제목. 8학기를 마치지 않은 학생의 '미충족'은 진행도 제목으로 바꾼다.
 * 확인 필요·충족·보류, 과목 목록이 없거나 이수 학기가 0이거나 8 이상이면 기존 제목을 그대로 쓴다.
 */
export function getHeroHeadline(
  result: EvaluationResult,
  courses: readonly (TermRow & Pick<Course, 'category'>)[],
): HeroHeadline {
  const summary = getResultSummary(result, courses);
  const progress = summarizeProgress(result, courses);
  if (
    summary.status !== 'unmet' ||
    progress === null ||
    progress.completedSemesters >= STANDARD_SEMESTERS
  ) {
    return { label: summary.label, caption: null, progress: false };
  }
  const unmetCount = collectRemaining(result).length;
  const label =
    progress.shortage > 0
      ? `졸업까지 ${progress.shortage}학점 · 요건 ${unmetCount}개 남음`
      : `졸업까지 요건 ${unmetCount}개 남음`;
  return {
    label,
    caption: `${progress.completedSemesters}학기 이수 · 재학 중 기준`,
    progress: true,
  };
}
