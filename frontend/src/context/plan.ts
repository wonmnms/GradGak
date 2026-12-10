// 수강 예정 과목 시뮬레이션(Phase 2) 보조 함수. 판정은 서버(/evaluate)가 하고 여기서는 계산하지 않는다.
import type { ApiClient, RequestOptions } from '../api/client.ts';
import type {
  CatalogCourseItem,
  Course,
  EvaluateRequest,
  EvaluationResult,
  RemainingCourse,
} from '../types/api';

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

/**
 * 결과 화면의 추천 과목을 수강 예정으로 넣을 때 쓸 이수구분.
 * 서버 과목 데이터에는 과목별 이수구분이 없어(courses.course_type 미적재) 추천이 나온 영역으로 정한다.
 * - 공학주제·설계 영역 과목은 전공 과목 → 전선(일반 프로그램 전공 학점은 전필·전선으로 센다)
 * - 수리와자연(수학·기초과학) 영역 과목 → 교선
 * - C프로그래밍·스마트사회와인공지능(구 명칭 포함)은 공학주제 목록에 있지만 교필 과목이라 교필
 * 모르는 영역이면 null을 돌려주고, 화면은 추측하지 않고 추가 버튼을 감춘다.
 */
const MAJOR_CATEGORY_IDS = ['engineering_subject', 'engineering_design'];
const MATH_SCIENCE_CATEGORY_IDS = ['basic_math_science', 'basic_math', 'basic_science'];
const REQUIRED_LIBERAL_NAMES = [
  'C프로그래밍',
  '스마트사회와인공지능',
  '인공지능과컴퓨팅사고',
  '컴퓨팅사고',
  '컴퓨터개론',
];

export function plannedCategoryFor(categoryId: string, courseName: string): string | null {
  if (REQUIRED_LIBERAL_NAMES.includes(courseName.trim())) return '교필';
  if (MAJOR_CATEGORY_IDS.includes(categoryId)) return '전선';
  if (MATH_SCIENCE_CATEGORY_IDS.includes(categoryId)) return '교선';
  return null;
}

/** 학수번호에서 가운데 4자리 과목번호. 형식이 다르면 null */
function courseNumberOf(code: string | null): string | null {
  const parts = code?.split('-') ?? [];
  return parts.length === 4 ? parts[2] : null;
}

/** 추천 과목과 같은 수강 예정 행의 위치. 과목번호가 겹치거나 과목명이 같으면 같은 과목으로 본다. 없으면 -1 */
export function findPlannedCourse(
  courses: readonly Course[],
  suggestion: Pick<RemainingCourse, 'name' | 'course_numbers'>,
): number {
  return courses.findIndex((course) => {
    if (!isPlannedCourse(course)) return false;
    const number = courseNumberOf(course.course_code);
    if (number !== null && suggestion.course_numbers.includes(number)) return true;
    return course.name.trim() === suggestion.name.trim();
  });
}

export interface PlannedSemester {
  year: number;
  term: '1' | '2';
}

/**
 * 수강 예정 과목을 넣을 기본 학기. 성적이 모두 빈 정규 학기가 있으면 그중 가장 늦은 학기,
 * 없으면 이력의 마지막 정규 학기 바로 다음 학기. 정규 학기가 하나도 없으면 null(호출한 쪽이 기본값을 정한다).
 */
export function defaultPlannedSemester(
  courses: readonly Pick<Course, 'year' | 'term' | 'grade'>[],
): PlannedSemester | null {
  const graded = new Set<string>();
  const blank = new Map<string, PlannedSemester>();
  let latest: PlannedSemester | null = null;
  const later = (a: PlannedSemester, b: PlannedSemester) =>
    a.year * 2 + Number(a.term) > b.year * 2 + Number(b.term);
  for (const course of courses) {
    if (course.term !== '1' && course.term !== '2') continue;
    const semester: PlannedSemester = { year: course.year, term: course.term };
    const key = course.year + '-' + course.term;
    if (course.grade?.trim()) graded.add(key);
    else blank.set(key, semester);
    if (latest === null || later(semester, latest)) latest = semester;
  }
  let blankLatest: PlannedSemester | null = null;
  for (const [key, semester] of blank) {
    if (graded.has(key)) continue;
    if (blankLatest === null || later(semester, blankLatest)) blankLatest = semester;
  }
  if (blankLatest) return blankLatest;
  if (!latest) return null;
  return latest.term === '1'
    ? { year: latest.year, term: '2' }
    : { year: latest.year + 1, term: '1' };
}

/**
 * 추천 과목으로 만든 수강 예정 행(성적 비움). 검수 화면의 수강 예정 과목 추가와 같은 형식이다.
 * 학점을 모르면 지어내지 않도록 null을 돌려준다.
 */
export function plannedCourseFromSuggestion(
  suggestion: RemainingCourse,
  category: string,
  semester: PlannedSemester = { year: new Date().getFullYear(), term: '1' },
): Course | null {
  if (suggestion.credits === null) return null;
  const [number] = suggestion.course_numbers;
  return {
    year: semester.year,
    term: semester.term,
    course_code: number ? plannedCourseCode(number) : null,
    name: suggestion.name,
    category,
    credits: suggestion.credits,
    grade: null,
    is_retake: false,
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
