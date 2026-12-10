import { useState } from 'react';
import { findPlannedCourse, isPlannedCourse, plannedCategoryFor } from '../../context/plan';
import type { Course } from '../../types/api';
import {
  CANDIDATE_PREVIEW_COUNT,
  collectRemaining,
  countPending,
  countedCreditsLabel,
  formatCredit,
  remainingCoursesLabel,
  visibleCandidates,
} from './results.presentation';
import type { RemainingItem } from './results.presentation';
import type { CreditCategory, EvaluationResult, RemainingCourse } from './result.types';
import styles from './ResultsPage.module.css';

export interface PlanActions {
  courses: Course[];
  busy: boolean;
  /** 추천 과목을 정한 이수구분으로 수강 예정에 넣고 다시 판정한다 */
  onAdd: (course: RemainingCourse, category: string) => void;
  /** courses 배열 위치의 수강 예정 과목을 빼고 다시 판정한다 */
  onRemove: (index: number) => void;
}

function CandidateList({ category, plan }: { category: CreditCategory; plan: PlanActions }) {
  const [expanded, setExpanded] = useState(false);
  const all = category.remaining_courses;
  const shown = visibleCandidates(all, expanded);
  const unknownCategory = all.some(
    (course) => plannedCategoryFor(category.id, course.name) === null,
  );
  return (
    <div className={styles.candidates}>
      <p className={styles.candidatesTitle}>{remainingCoursesLabel(all)}</p>
      <ul>
        {shown.map((course, index) => {
          const counted = countedCreditsLabel(category, course);
          const plannedIndex = findPlannedCourse(plan.courses, course);
          const courseCategory = plannedCategoryFor(category.id, course.name);
          return (
            <li key={course.name + index}>
              <div className={styles.candidateName}>
                <span>{course.name}</span>
                <span className={styles.candidateMeta}>
                  {formatCredit(course.credits)}학점{counted && ' · ' + counted}
                </span>
              </div>
              {plannedIndex >= 0 ? (
                <span className={styles.candidateActions}>
                  <span className={styles.addedTag}>✓ 추가됨</span>
                  <button
                    type="button"
                    className={styles.linkButton}
                    disabled={plan.busy}
                    onClick={() => plan.onRemove(plannedIndex)}
                  >
                    빼기
                  </button>
                </span>
              ) : (
                courseCategory !== null &&
                course.credits !== null && (
                  <button
                    type="button"
                    className={styles.addButton}
                    disabled={plan.busy}
                    onClick={() => plan.onAdd(course, courseCategory)}
                    aria-label={`${course.name} 수강 예정에 추가`}
                  >
                    + 수강 예정에 추가
                  </button>
                )
              )}
            </li>
          );
        })}
      </ul>
      {all.length > CANDIDATE_PREVIEW_COUNT && (
        <button
          type="button"
          className={styles.linkButton}
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? '접기' : `더 보기 (${all.length - CANDIDATE_PREVIEW_COUNT}개)`}
        </button>
      )}
      <p className={styles.hint}>
        개설 학기와 선수과목은 확인하지 않은 목록입니다.
        {unknownCategory && ' 추가 버튼이 없는 과목은 검수 화면에서 직접 추가해 주세요.'}
      </p>
    </div>
  );
}

function RemainingCard({ item, plan }: { item: RemainingItem; plan: PlanActions }) {
  const candidates = item.category?.remaining_courses ?? [];
  return (
    <li className={styles.remainingCard}>
      <div className={styles.remainingHead}>
        <div>
          <span className={styles.scopeTag}>{item.scope}</span>
          <h3>{item.label}</h3>
        </div>
        <strong className={styles.shortage}>
          <span aria-hidden="true">! </span>
          {item.shortage}
        </strong>
      </div>
      {item.category && candidates.length > 0 && (
        <CandidateList category={item.category} plan={plan} />
      )}
    </li>
  );
}

function PlannedList({ plan }: { plan: PlanActions }) {
  const planned = plan.courses
    .map((course, index) => ({ course, index }))
    .filter(({ course }) => isPlannedCourse(course));
  if (planned.length === 0) return null;
  return (
    <div className={styles.plannedBox}>
      <h3>추가한 수강 예정 과목 {planned.length}개</h3>
      <ul>
        {planned.map(({ course, index }) => (
          <li key={index + '-' + course.name}>
            <span>
              {course.name}
              <span className={styles.candidateMeta}>
                {' '}
                {formatCredit(course.credits)}학점 · 이수구분 {course.category}
              </span>
            </span>
            <button
              type="button"
              className={styles.linkButton}
              disabled={plan.busy}
              onClick={() => plan.onRemove(index)}
            >
              빼기
            </button>
          </li>
        ))}
      </ul>
      <p className={styles.hint}>
        이수구분이 다르면 검수 화면에서 고칠 수 있습니다. 일반 프로그램 전공 학점은
        이수구분(전필·전선)으로 셉니다.
      </p>
    </div>
  );
}

/** 미충족 항목을 한곳에 모은 목록. 수강 예정 과목이 있으면 수강 후에도 남는 요건을 보여 준다 */
export default function RemainingSection({
  result,
  simulated,
  plan,
  status,
  error,
}: {
  result: EvaluationResult;
  simulated: boolean;
  plan: PlanActions;
  status: string;
  error: string | null;
}) {
  const items = collectRemaining(result);
  return (
    <section className={styles.section} aria-labelledby="remaining-title">
      <h2 id="remaining-title">남은 요건 {items.length > 0 && <span>{items.length}개</span>}</h2>
      <p className={styles.sectionLead}>
        {simulated
          ? '수강 예정 과목을 모두 들은 뒤에도 남는 요건입니다.'
          : '졸업까지 아직 충족하지 못한 요건입니다.'}
      </p>
      <PlannedList plan={plan} />
      <p className={styles.planStatus} aria-live="polite">
        {status}
      </p>
      {error && (
        <div className={styles.planError} role="alert">
          {error}
        </div>
      )}
      {items.length === 0 ? (
        countPending(result) > 0 ? (
          <p className={styles.emptyPending}>
            미충족 요건은 없지만, 판정 보류 항목이 있어 졸업 가능으로 확정되지 않았습니다.
          </p>
        ) : (
          <p className={styles.allMet}>
            <span aria-hidden="true">✓ </span>
            {simulated
              ? '수강 예정 과목까지 들으면 남은 요건이 없습니다.'
              : '남은 요건이 없습니다.'}
          </p>
        )
      ) : (
        <ul className={styles.remainingList}>
          {items.map((item) => (
            <RemainingCard key={item.key} item={item} plan={plan} />
          ))}
        </ul>
      )}
    </section>
  );
}
