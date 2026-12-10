import type { Course } from '../../types/api';
import type {
  CourseNotice,
  CommonRequirement,
  CreditCategory,
  RemainingCourse,
  CountRequirement,
  CreditRequirement,
  EvaluationResult,
  ProgramResult,
  ResultStatus,
} from './result.types';

export const statusLabels: Record<ResultStatus, string> = {
  met: '충족',
  unmet: '미충족',
  pending: '판정 보류',
};

export function hasCourseCount(item: CommonRequirement): item is CountRequirement {
  return 'required_count' in item && 'completed_count' in item && 'courses' in item;
}
/** 판정할 수 없는 숫자(null)는 '—'로 표시합니다. */
export function formatCredit(value: number | null): string {
  return value === null || !Number.isFinite(value) ? '—' : String(value);
}
export function creditProgress(total: CreditRequirement): number {
  const { required, earned } = total;
  if (required === null || earned === null) return 0;
  if (!Number.isFinite(required) || !Number.isFinite(earned) || required <= 0) return 0;
  return Math.min(100, Math.max(0, Math.round((earned / required) * 100)));
}
export function progressLabel(total: CreditRequirement): string {
  if (total.required === null || total.earned === null) return '총학점 이수율 —';
  return '총학점 기준 ' + creditProgress(total) + '% 이수';
}
/**
 * missing_required_courses를 확정된 전체 목록으로 보면 안 되는지.
 * 서버는 과목 그룹에서만 미이수 필수과목을 계산하고, 영역 과목 목록이 없으면 영역을 pending으로 둡니다.
 * 프로그램 status는 unmet이 우선이라 pending을 가릴 수 있어 영역·pending_data·전체 판정을 직접 봅니다.
 */
export function isMissingListUnsettled(program: ProgramResult, result: EvaluationResult): boolean {
  return (
    result.graduation_status === 'pending' ||
    program.categories.some((category) => category.status === 'pending') ||
    result.pending_data.length > 0
  );
}
export function remainingCoursesLabel(courses: RemainingCourse[]): string {
  return '들을 수 있는 과목 ' + courses.length + '개';
}
/** 이 영역에서 따로 인정하는 학점 표시. 값이 없으면 null이라 화면에서 생략합니다. */
export function countedCreditsLabel(
  category: Pick<CreditCategory, 'label'>,
  course: RemainingCourse,
): string | null {
  return course.counted_credits === null
    ? null
    : category.label + ' ' + formatCredit(course.counted_credits) + '학점';
}
export function remainingLabel(total: CreditRequirement): string {
  if (total.remaining === null) return '부족 학점 판정 보류';
  return total.remaining > 0 ? total.remaining + '학점 부족' : '부족 학점 없음';
}
const summaryLabels: Record<ResultStatus, string> = {
  met: '졸업요건 충족',
  unmet: '졸업요건 미충족',
  pending: '졸업요건 판정 보류',
};
/** 백엔드 AMBIGUOUS_REASON의 일부. 후보가 여러 개라 확정하지 못한 안내를 알아보는 데 씁니다. */
const AMBIGUOUS_MARK = '후보가 여러 개';
const LIBERAL_CATEGORIES = ['교필', '교선'];

/** 과목 데이터와 매칭되지 않은 과목을 교양(liberal)과 그 외(other)로 나눕니다. */
export function splitUnmatched(
  result: Pick<EvaluationResult, 'unmatched_courses'>,
  courses: readonly Pick<Course, 'category'>[],
): { liberal: CourseNotice[]; other: CourseNotice[] } {
  const liberal: CourseNotice[] = [];
  const other: CourseNotice[] = [];
  for (const notice of result.unmatched_courses) {
    const category = courses[notice.index]?.category.trim() ?? '';
    const isLiberal =
      LIBERAL_CATEGORIES.includes(category) && !notice.reason.includes(AMBIGUOUS_MARK);
    (isLiberal ? liberal : other).push(notice);
  }
  return { liberal, other };
}
/** 단일 과목 필수 이수 그룹(과목 1개, 필요 1과목)인지. 개수·목록 대신 한 줄로 보여 줍니다. */
export function isSingleCourseGroup(item: CountRequirement): boolean {
  return item.courses.length === 1 && item.required_count === 1;
}
// 판정은 응답값을 그대로 사용합니다. review는 API status가 아니라 표시 전용 상태입니다.
// 교양 영역은 이수구분으로 합산하므로 교양 과목이 과목 데이터에 없어도 판정에 반영된다.
export function getResultSummary(
  result: EvaluationResult,
  courses: readonly Pick<Course, 'category'>[] = [],
) {
  if (splitUnmatched(result, courses).other.length > 0) {
    return { status: 'review' as const, label: '확인 필요', needsReview: true };
  }
  return {
    status: result.graduation_status,
    label: summaryLabels[result.graduation_status],
    needsReview: false,
  };
}
