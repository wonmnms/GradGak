import { CATEGORY_OPTIONS, plannedCategoryFor } from '../../context/plan.ts';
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
export const programShortLabels = { engineering: '공학', general: '일반' } as const;

/** 남은 요건 카드에 보여 줄 들을 수 있는 과목 하나 */
export interface Candidate extends RemainingCourse {
  /** 영역 인정 학점 같은 부가 표시. 없으면 null */
  detail: string | null;
  /** 수강 예정으로 넣을 때 쓸 이수구분. 모르면 null이라 추가 버튼을 감춘다 */
  classification: string | null;
}

/** "남은 요건" 카드 하나. 미충족 항목만 담는다 */
export interface RemainingItem {
  key: string;
  label: string;
  /** '공학'·'일반'·'공학·일반'·'공통' */
  scope: string;
  /** 예: '3학점 부족', '1과목 부족', '아직 충족하지 않음' */
  shortage: string;
  /** 들을 수 있는 과목. 영역은 remaining_courses, 과목 요건은 아직 이수하지 않은 지정 과목 */
  candidates: Candidate[];
}

function categoryCandidates(category: CreditCategory): Candidate[] {
  return category.remaining_courses.map((course) => ({
    ...course,
    detail: countedCreditsLabel(category, course),
    classification: plannedCategoryFor(category.id, course.name),
  }));
}

/** 학수번호(4자리 과목번호 또는 KLAS 학정번호)에서 과목번호 */
function numberFromCode(code: string | null): string | null {
  if (!code) return null;
  const parts = code.trim().split('-');
  if (parts.length === 4) return parts[2];
  return parts.length === 1 && parts[0] ? parts[0] : null;
}

/**
 * 과목 요건의 아직 이수하지 않은 과목. 학점·이수구분은 응답에 이미 있는 값만 쓴다:
 * 같은 과목이 영역의 remaining_courses에 있으면 그 항목을, 없으면 missing_required_courses의 학점과
 * 이수구분(전필·전선·교필·교선일 때만)을 쓴다. 학점을 모르면 추가 버튼 없이 이름만 보인다.
 */
function groupCandidates(group: CountRequirement, result: EvaluationResult): Candidate[] {
  const categories = result.program_results.flatMap((program) => program.categories);
  const missing = result.program_results.flatMap((program) => program.missing_required_courses);
  return group.courses
    .filter((course) => !course.completed)
    .map((course) => {
      const number = numberFromCode(course.course_code);
      const same = (item: { name: string; course_numbers: string[] }) =>
        item.name.trim() === course.name.trim() ||
        (number !== null && item.course_numbers.includes(number));
      for (const category of categories) {
        const found = category.remaining_courses.find(same);
        if (found) {
          return {
            ...found,
            detail: countedCreditsLabel(category, found),
            classification: plannedCategoryFor(category.id, found.name),
          };
        }
      }
      const listed = missing.find(
        (item) =>
          item.name.trim() === course.name.trim() ||
          (number !== null && numberFromCode(item.course_code) === number),
      );
      const listedCategory = listed?.category?.trim() ?? '';
      return {
        name: course.name,
        course_numbers: number === null ? [] : [number],
        credits: listed?.credits ?? null,
        counted_credits: null,
        detail: null,
        classification: CATEGORY_OPTIONS.includes(listedCategory) ? listedCategory : null,
      };
    });
}

function creditShortage(item: CreditRequirement): string {
  return item.remaining === null
    ? '부족 학점 확인 필요'
    : formatCredit(item.remaining) + '학점 부족';
}

function countShortage(item: CountRequirement): string {
  return Math.max(item.required_count - item.completed_count, 0) + '과목 부족';
}

/** 공통 요건과 프로그램별 총학점·영역·과목 요건 중 미충족 항목을 화면 순서대로 모은다 */
export function collectRemaining(result: EvaluationResult): RemainingItem[] {
  const items: RemainingItem[] = [];
  for (const item of result.common_requirements) {
    if (item.status !== 'unmet') continue;
    items.push({
      key: 'common-' + item.id,
      label: item.label,
      scope: '공통',
      shortage: hasCourseCount(item) ? countShortage(item) : '아직 충족하지 않음',
      candidates: hasCourseCount(item) ? groupCandidates(item, result) : [],
    });
  }
  // 공학·일반 총학점 부족량이 같으면 카드 하나로 합친다(다르면 따로 둔다).
  const totals = result.program_results.filter((program) => program.total.status === 'unmet');
  const mergeTotals =
    totals.length === 2 && creditShortage(totals[0].total) === creditShortage(totals[1].total);
  for (const program of result.program_results) {
    const scope = programShortLabels[program.program];
    if (program.total.status === 'unmet') {
      if (!mergeTotals) {
        items.push({
          key: program.program + '-total',
          label: '총학점',
          scope,
          shortage: creditShortage(program.total),
          candidates: [],
        });
      } else if (program === totals[0]) {
        items.push({
          key: 'total',
          label: '총학점',
          scope: totals.map((item) => programShortLabels[item.program]).join('·'),
          shortage: creditShortage(program.total),
          candidates: [],
        });
      }
    }
    for (const category of program.categories) {
      if (category.status !== 'unmet') continue;
      items.push({
        key: program.program + '-' + category.id,
        label: category.label,
        scope,
        shortage: creditShortage(category),
        candidates: categoryCandidates(category),
      });
    }
    for (const group of program.course_groups) {
      if (group.status !== 'unmet') continue;
      items.push({
        key: program.program + '-group-' + group.id,
        label: group.label,
        scope,
        shortage: countShortage(group),
        candidates: groupCandidates(group, result),
      });
    }
  }
  return items;
}

/** 판정 보류 항목 수(공통 요건·총학점·영역·과목 요건) */
export function countPending(result: EvaluationResult): number {
  let count = result.common_requirements.filter((item) => item.status === 'pending').length;
  for (const program of result.program_results) {
    if (program.total.status === 'pending') count += 1;
    count += program.categories.filter((item) => item.status === 'pending').length;
    count += program.course_groups.filter((item) => item.status === 'pending').length;
  }
  return count;
}

/** 긴 추천 목록은 처음 몇 개만 보여 주고 '더 보기'로 펼친다 */
export const CANDIDATE_PREVIEW_COUNT = 6;
export function visibleCandidates<T>(items: readonly T[], expanded: boolean): T[] {
  return expanded ? [...items] : items.slice(0, CANDIDATE_PREVIEW_COUNT);
}

/** 상태 글자 앞에 붙이는 기호. 색만으로 상태를 구분하지 않도록 쓴다 */
export const statusGlyphs: Record<ResultStatus, string> = {
  met: '✓',
  unmet: '!',
  pending: '…',
};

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
