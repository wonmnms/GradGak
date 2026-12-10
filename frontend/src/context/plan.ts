// 수강 예정 과목 시뮬레이션(Phase 2) 보조 함수. 판정은 서버(/evaluate)가 하고 여기서는 계산하지 않는다.
import type { ApiClient, RequestOptions } from '../api/client.ts';
import type { CatalogCourseItem, Course, EvaluateRequest, EvaluationResult } from '../types/api';

/** 성적이 없는 과목(수강 예정·수강 중). 서버도 include_planned일 때 같은 기준으로 이수로 본다 */
export function isPlannedCourse(course: Pick<Course, 'grade'>): boolean {
  return !course.grade?.trim();
}

export function hasPlannedCourses(courses: readonly Pick<Course, 'grade'>[]): boolean {
  return courses.some(isPlannedCourse);
}

/** 이수구분 입력 예시. 이수구분이 학점이 들어갈 영역(전공·교양 등)을 정한다 */
export const CATEGORY_OPTIONS: readonly string[] = ['전필', '전선', '교필', '교선'];

/**
 * 4자리 과목번호로 KLAS 학정번호 형식(`학과코드(4)-난이도(1)-과목번호(4)-분반(2)`)의 값을 만든다.
 * 서버는 가운데 과목번호만 비교하므로(docs/course-matching.md) 나머지 칸은 0으로 채운다.
 */
export function plannedCourseCode(courseNumber: string): string {
  return `0000-0-${courseNumber}-00`;
}

/** 자동완성 목록에서 과목명이 정확히 같은 첫 과목. 없으면 null */
export function findSuggestion(
  suggestions: readonly CatalogCourseItem[],
  name: string,
): CatalogCourseItem | null {
  const target = name.trim();
  return suggestions.find((item) => item.name === target) ?? null;
}

/** 자동완성 과목으로 채울 값. 과목번호가 없으면 학정번호를 비워 과목명으로 매칭하게 둔다 */
export function suggestionFields(item: CatalogCourseItem): {
  name: string;
  course_code: string | null;
  credits: number | null;
} {
  const [number] = item.course_numbers;
  return {
    name: item.name,
    course_code: number ? plannedCourseCode(number) : null,
    credits: item.credits,
  };
}

export interface EvaluationOutcome {
  /** 현재 이수 상태(수강 예정 과목 제외) */
  current: EvaluationResult;
  /** 수강 예정 과목을 이수한 것으로 본 결과. 수강 예정 과목이 없으면 null */
  simulated: EvaluationResult | null;
}

/**
 * 수강 예정 과목이 있으면 현재 상태와 시뮬레이션을 함께 요청하고, 없으면 지금처럼 한 번만 요청한다.
 * 둘 중 하나라도 실패하면 오류를 그대로 던진다(일부 결과만 보여 주지 않음).
 */
export async function evaluateWithPlan(
  client: Pick<ApiClient, 'evaluate'>,
  request: EvaluateRequest,
  options?: RequestOptions,
): Promise<EvaluationOutcome> {
  if (!hasPlannedCourses(request.courses)) {
    return { current: await client.evaluate(request, options), simulated: null };
  }
  const [current, simulated] = await Promise.all([
    client.evaluate({ ...request, include_planned: false }, options),
    client.evaluate({ ...request, include_planned: true }, options),
  ]);
  return { current, simulated };
}
