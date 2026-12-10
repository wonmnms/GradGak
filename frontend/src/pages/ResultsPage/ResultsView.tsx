import Button from '../../components/Button/Button';
import {
  collectRemaining,
  countPending,
  creditProgress,
  formatCredit,
  getResultSummary,
  hasCourseCount,
  isMissingListUnsettled,
  isSingleCourseGroup,
  programShortLabels,
  progressLabel,
  remainingLabel,
  splitUnmatched,
  statusGlyphs,
  statusLabels,
} from './results.presentation';
import { STANDARD_SEMESTERS } from './progress.constants.ts';
import {
  getHeroHeadline,
  neededLabel,
  PROGRESS_CAPTION,
  signedCredits,
  summarizeProgress,
} from './results.progress.ts';
import { StatusBadge, StatusText } from './StatusText';
import type { Course } from '../../types/api';
import type {
  CommonRequirement,
  CourseNotice,
  EvaluationResult,
  Program,
  ProgramResult,
  ResultStatus,
} from './result.types';
import styles from './ResultsPage.module.css';

const programTitles: Record<Program, string> = {
  engineering: '공학 프로그램',
  general: '일반 프로그램',
};
const rowStyles: Record<ResultStatus, string | undefined> = {
  met: styles.rowMet,
  unmet: styles.rowUnmet,
  pending: styles.rowPending,
};

const summaryDescriptions: Record<ResultStatus, string> = {
  met: '공통 요건과 프로그램 요건을 모두 충족했습니다.',
  unmet: '아직 충족하지 못한 요건이 있습니다. 아래 "남은 요건"을 확인하세요.',
  pending:
    '일부 요건은 규칙 데이터가 없어 판정하지 않았습니다. 미충족 항목이 없어도 졸업 가능으로 보지 마세요.',
};

/** 결과 맨 위: 최종 판정과 핵심 숫자. 수강 예정 과목이 있으면 현재 → 수강 후를 함께 보여 준다 */
export function VerdictHero({
  result,
  simulation,
  courses,
}: {
  result: EvaluationResult;
  simulation: EvaluationResult | null;
  courses: Course[];
}) {
  const summary = getResultSummary(result, courses);
  const headline = getHeroHeadline(result, courses);
  const progress = headline.progress ? summarizeProgress(result, courses) : null;
  const progressAfter = progress && simulation ? summarizeProgress(simulation, courses) : null;
  const unmetCount = collectRemaining(result).length;
  const pendingCount = countPending(result);
  return (
    <section
      className={
        styles.hero +
        ' ' +
        (headline.progress ? styles['hero-progress'] : styles['hero-' + summary.status])
      }
      aria-labelledby="graduation-title"
      aria-live="polite"
    >
      <p className={styles.heroEyebrow}>
        {headline.progress
          ? '졸업까지 남은 것'
          : simulation
            ? '최종 졸업 판정 · 현재 기준'
            : '최종 졸업 판정'}
      </p>
      <h2
        id="graduation-title"
        className={
          styles.heroTitle +
          ' ' +
          (headline.progress ? styles.heroTitleNeutral : styles[summary.status])
        }
      >
        {!headline.progress && (
          <span aria-hidden="true">
            {summary.status === 'review' ? '!' : statusGlyphs[summary.status]}{' '}
          </span>
        )}
        {headline.label}
      </h2>
      {headline.caption && <p className={styles.heroCaption}>{headline.caption}</p>}
      <p className={styles.heroText}>
        {summary.needsReview
          ? `서버 판정은 '${statusLabels[result.graduation_status]}'이지만, 과목 데이터와 맞지 않아 판정에서 빠진 과목이 있습니다. 아래 과목을 먼저 확인하세요.`
          : summaryDescriptions[result.graduation_status]}
      </p>
      {simulation && (
        <p className={styles.heroPlan}>
          수강 예정 과목을 들으면: <StatusText status={result.graduation_status} /> →{' '}
          <StatusText status={simulation.graduation_status} />
        </p>
      )}
      <dl className={styles.facts}>
        {result.program_results.map((program) => {
          const after = simulation?.program_results.find(
            (item) => item.program === program.program,
          );
          return (
            <div key={program.program}>
              <dt>{programShortLabels[program.program]} 총학점</dt>
              <dd>
                <strong>{formatCredit(program.total.earned)}</strong>
                <span> / {formatCredit(program.total.required)}학점</span>
                {after && (
                  <span className={styles.factAfter}>
                    수강 후 {formatCredit(after.total.earned)}
                  </span>
                )}
              </dd>
            </div>
          );
        })}
        <div>
          <dt>미충족 요건</dt>
          <dd>
            <strong>{unmetCount}</strong>
            <span>개</span>
            {simulation && (
              <span className={styles.factAfter}>
                수강 후 {collectRemaining(simulation).length}개
              </span>
            )}
          </dd>
        </div>
        {pendingCount > 0 && (
          <div>
            <dt>판정 보류</dt>
            <dd>
              <strong>{pendingCount}</strong>
              <span>개</span>
            </dd>
          </div>
        )}
      </dl>
      {progress && (
        <>
          <dl className={styles.facts + ' ' + styles.progressFacts} aria-label="학기별 진행도">
            <div>
              <dt>이수 학기</dt>
              <dd>
                <strong>{progress.completedSemesters}학기</strong>
                <span> / {STANDARD_SEMESTERS}학기</span>
                {progress.plannedSemesters > 0 && (
                  <span className={styles.factAfter}>
                    수강 중·예정 {progress.plannedSemesters}학기
                  </span>
                )}
              </dd>
            </div>
            <div>
              <dt>평균 속도</dt>
              <dd>
                <strong>{signedCredits(progress.earnedTotal - progress.averagePaceCredits)}</strong>
                <span>학점</span>
                <span className={styles.factAfter}>
                  {progress.completedSemesters}학기 평균 {progress.averagePaceCredits}학점 · 현재{' '}
                  {progress.earnedTotal}학점 (
                  {signedCredits(progress.earnedTotal - progress.averagePaceCredits)})
                </span>
              </dd>
            </div>
            <div>
              <dt>남은 학기</dt>
              <dd>
                <strong>{progress.remainingSemesters}학기</strong>
                <span className={styles.factAfter}>{neededLabel(progress)}</span>
                {progressAfter && (
                  <span className={styles.factAfter}>
                    수강 후{' '}
                    {progressAfter.neededPerSemester === null
                      ? '부족 학점 없음'
                      : `학기당 ${progressAfter.neededPerSemester}학점 필요`}
                  </span>
                )}
              </dd>
            </div>
          </dl>
          <p className={styles.progressCaption}>{PROGRESS_CAPTION}</p>
        </>
      )}
    </section>
  );
}

function NoticeList({ items }: { items: CourseNotice[] }) {
  return (
    <ul className={styles.noticeList}>
      {items.map((course) => (
        <li key={course.index + '-' + course.reason}>
          <strong>{course.name}</strong>
          <p>
            검수 목록 {course.index + 1}번째 과목 · {course.reason}
          </p>
        </li>
      ))}
    </ul>
  );
}

/** 과목 데이터와 맞지 않은(교양 외) 과목. 판정이 바뀔 수 있어 판정 바로 아래에 눈에 띄게 둔다 */
export function ReviewNeeded({
  result,
  courses,
  onEdit,
}: {
  result: EvaluationResult;
  courses: Course[];
  onEdit: () => void;
}) {
  const { other } = splitUnmatched(result, courses);
  if (other.length === 0) return null;
  return (
    <section className={styles.warningPanel} aria-labelledby="unmatched-title">
      <h2 id="unmatched-title">
        <span aria-hidden="true">! </span>확인이 필요한 과목 {other.length}개
      </h2>
      <p>
        과목 데이터와 맞지 않아 과목·그룹 판정에서 빠졌습니다(인정 성적이면 총학점에는 포함). 검수
        화면에서 과목명과 학수번호를 확인해 주세요.
      </p>
      <NoticeList items={other} />
      <Button variant="secondary" onClick={onEdit}>
        검수 화면에서 확인
      </Button>
    </section>
  );
}

function RequirementList({ items }: { items: CommonRequirement[] }) {
  return (
    <ul className={styles.requirements}>
      {items.map((item) => {
        const compact = hasCourseCount(item) && isSingleCourseGroup(item);
        return (
          <li key={item.id} className={rowStyles[item.status]}>
            <div className={styles.requirementRow}>
              <strong>{item.label}</strong>
              <span className={styles.requirementValue}>
                {hasCourseCount(item) && !compact && (
                  <span className={styles.detail}>
                    {item.completed_count}과목 이수 / {item.required_count}과목 필요
                  </span>
                )}
                <StatusBadge status={item.status} />
              </span>
            </div>
            {hasCourseCount(item) && !compact && (
              <details className={styles.courseDetails}>
                <summary>
                  지정 과목 {item.courses.length}개 중 {item.required_count}개 이상 이수 · 과목 보기
                </summary>
                <p className={styles.hint}>아래 과목을 전부 들어야 한다는 뜻은 아닙니다.</p>
                <ul>
                  {item.courses.map((course, index) => (
                    <li key={(course.course_code ?? course.name) + '-' + index}>
                      <span>{course.name}</span>
                      <span className={course.completed ? styles.met : styles.detail}>
                        {course.completed ? '✓ 이수' : '미이수'}
                      </span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function ProgramCard({ result }: { result: ProgramResult }) {
  const title = programTitles[result.program];
  const { total } = result;
  const percent = creditProgress(total);
  return (
    <section className={styles.card} aria-labelledby={result.program + '-title'}>
      <div className={styles.cardHeader}>
        <h3 id={result.program + '-title'}>{title}</h3>
        <StatusBadge status={result.status} />
      </div>
      <p className={styles.total}>
        <strong>{formatCredit(total.earned)}</strong>
        <span> / {formatCredit(total.required)}학점</span>
      </p>
      <div
        className={styles.progress}
        role="progressbar"
        aria-label={title + ' 총학점 이수율'}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
      >
        <span style={{ width: percent + '%' }} />
      </div>
      <div className={styles.progressLabels}>
        <span>{progressLabel(total)}</span>
        <span>{remainingLabel(total)}</span>
      </div>
      <div className={styles.tableScroll}>
        <table className={styles.creditTable}>
          <caption>요건별 학점 (단위: 학점)</caption>
          <thead>
            <tr>
              <th scope="col">구분</th>
              <th scope="col">이수 / 요구</th>
              <th scope="col">부족</th>
              <th scope="col">상태</th>
            </tr>
          </thead>
          <tbody>
            {result.categories.map((item) => (
              <tr key={item.id} className={rowStyles[item.status]}>
                <th scope="row">
                  {item.label}
                  {item.status === 'pending' && item.reason && (
                    <span className={styles.reason}>{item.reason}</span>
                  )}
                </th>
                <td>
                  {formatCredit(item.earned)} / {formatCredit(item.required)}
                </td>
                <td className={styles.remaining}>
                  {item.remaining === 0 ? '—' : formatCredit(item.remaining)}
                </td>
                <td>
                  <StatusText status={item.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {result.categories.some((item) => item.status === 'pending') && (
        <p className={styles.hint}>— 표시는 규칙 데이터가 없어 아직 계산하지 않은 값입니다.</p>
      )}
      {result.course_groups.length > 0 && (
        <>
          <h4 className={styles.subheading}>프로그램별 선택 과목 요건</h4>
          <RequirementList items={result.course_groups} />
        </>
      )}
    </section>
  );
}

/** 공통 요건·프로그램별 상세·미이수 필수과목 */
export function ResultDetails({ result }: { result: EvaluationResult }) {
  return (
    <>
      <section className={styles.section} aria-labelledby="common-title">
        <h2 id="common-title">공통 요건</h2>
        <p className={styles.hint}>프로그램과 관계없이 한 번만 확인하는 요건입니다.</p>
        {result.common_requirements.length > 0 ? (
          <div className={styles.card}>
            <RequirementList items={result.common_requirements} />
          </div>
        ) : (
          <p className={styles.empty}>응답에 공통 요건이 없습니다.</p>
        )}
      </section>
      <section className={styles.section} aria-labelledby="program-title">
        <h2 id="program-title">프로그램별 학점</h2>
        <div className={styles.grid}>
          {result.program_results.map((program) => (
            <ProgramCard key={program.program} result={program} />
          ))}
        </div>
      </section>
      <section className={styles.section} aria-labelledby="missing-title">
        <h2 id="missing-title">미이수 필수과목</h2>
        <p className={styles.hint}>
          각각 반드시 들어야 하는 필수과목 중 아직 듣지 않은 과목입니다.
        </p>
        <div className={styles.grid}>
          {result.program_results.map((program) => (
            <section
              key={program.program}
              className={styles.card}
              aria-labelledby={program.program + '-missing'}
            >
              <h3 id={program.program + '-missing'}>{programTitles[program.program]}</h3>
              {program.missing_required_courses.length === 0 ? (
                isMissingListUnsettled(program, result) ? (
                  <p className={styles.emptyPending}>
                    목록에는 없지만, 일부 요건이 판정 보류라 확정된 결과는 아닙니다.
                  </p>
                ) : (
                  <p className={styles.empty}>✓ 미이수 필수과목이 없습니다.</p>
                )
              ) : (
                <>
                  {isMissingListUnsettled(program, result) && (
                    <p className={styles.emptyPending}>
                      일부 요건이 판정 보류라 아래 목록이 전부가 아닐 수 있습니다.
                    </p>
                  )}
                  <ul className={styles.courseList}>
                    {program.missing_required_courses.map((course, index) => (
                      <li key={(course.course_code ?? course.name) + '-' + index}>
                        <div>
                          <strong>{course.name}</strong>
                          {(course.category || course.course_code) && (
                            <p>
                              {[course.category, course.course_code].filter(Boolean).join(' · ')}
                            </p>
                          )}
                        </div>
                        {course.credits !== null && <span>{course.credits}학점</span>}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </section>
          ))}
        </div>
      </section>
    </>
  );
}

/** 판정 안내·데이터에 없는 교양 과목·제외 과목. 결과를 다 본 뒤 확인하도록 아래쪽에 차분하게 둔다 */
export function ResultNotices({
  result,
  courses,
}: {
  result: EvaluationResult;
  courses: Course[];
}) {
  const { liberal } = splitUnmatched(result, courses);
  if (result.warnings.length === 0 && liberal.length === 0 && result.excluded_courses.length === 0)
    return null;
  return (
    <section className={styles.section} aria-labelledby="notices-title">
      <h2 id="notices-title">참고 안내</h2>
      {result.warnings.length > 0 && (
        <details className={styles.noticeBox} open>
          <summary>판정 안내 {result.warnings.length}건</summary>
          <ul>
            {result.warnings.map((warning, index) => (
              <li key={index + '-' + warning}>{warning}</li>
            ))}
          </ul>
        </details>
      )}
      {liberal.length > 0 && (
        <details className={styles.noticeBox}>
          <summary>과목 데이터에 없는 교양 과목 {liberal.length}개 (교양 학점에는 반영됨)</summary>
          <ul>
            {liberal.map((course) => (
              <li key={course.index + '-' + course.reason}>{course.name}</li>
            ))}
          </ul>
        </details>
      )}
      {result.excluded_courses.length > 0 && (
        <details className={styles.noticeBox}>
          <summary>판정에서 제외한 과목 {result.excluded_courses.length}개</summary>
          <p className={styles.hint}>
            F·NP·빈 성적·(삭제)·재수강 중복·중복 입력 때문에 학점과 이수에서 빠진 과목입니다. 잘못
            빠졌다면 검수 화면에서 성적과 재수강 표시를 확인해 주세요.
          </p>
          <NoticeList items={result.excluded_courses} />
        </details>
      )}
    </section>
  );
}
