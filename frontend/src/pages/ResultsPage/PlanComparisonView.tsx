import { formatCredit, statusLabels } from './results.presentation';
import type { PlanComparison } from './results.comparison';
import type { Program, ResultStatus } from './result.types';
import styles from './ResultsPage.module.css';

const programTitles: Record<Program, string> = {
  engineering: '공학 프로그램',
  general: '일반 프로그램',
};

function StatusText({ status }: { status: ResultStatus | null }) {
  if (status === null) return <span className={styles.detail}>—</span>;
  return <span className={styles[status]}>{statusLabels[status]}</span>;
}

/** 현재 이수 상태와 수강 예정 과목을 반영한 결과를 간단히 비교한다. */
export default function PlanComparisonView({ comparison }: { comparison: PlanComparison }) {
  return (
    <section className={styles.comparisonCard} aria-labelledby="plan-comparison-title">
      <p className={styles.eyebrow}>수강 계획 시뮬레이션</p>
      <h2 id="plan-comparison-title">수강 예정 과목을 들으면 이렇게 바뀝니다</h2>
      <p className={styles.comparisonOverall}>
        최종 판정: 현재 <StatusText status={comparison.beforeStatus} /> → 수강 후{' '}
        <StatusText status={comparison.afterStatus} />
      </p>
      {comparison.newlyMet.length > 0 ? (
        <p className={styles.newlyMet}>
          수강 후 충족으로 바뀌는 요건: {comparison.newlyMet.join(', ')}
        </p>
      ) : (
        <p className={styles.hint}>
          수강 예정 과목으로 미충족에서 충족으로 바뀌는 요건은 없습니다.
        </p>
      )}
      <div className={styles.comparisonGrid}>
        {comparison.programs.map((program) => (
          <table key={program.program} className={styles.creditTable}>
            <caption>
              {programTitles[program.program]} · <StatusText status={program.beforeStatus} /> →{' '}
              <StatusText status={program.afterStatus} /> · 단위: 학점
            </caption>
            <thead>
              <tr>
                <th scope="col">구분</th>
                <th scope="col">현재</th>
                <th scope="col">수강 후</th>
              </tr>
            </thead>
            <tbody>
              {program.rows.map((row) => (
                <tr key={row.id} className={row.becameMet ? styles.becameMet : undefined}>
                  <th scope="row">
                    {row.label}
                    {row.becameMet && <span className={styles.met}> 충족으로 바뀜</span>}
                  </th>
                  <td>
                    {formatCredit(row.before)} / {formatCredit(row.required)}
                  </td>
                  <td>
                    {formatCredit(row.after)} / {formatCredit(row.required)}{' '}
                    <StatusText status={row.afterStatus} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ))}
      </div>
      <p className={styles.hint}>
        수강 예정 과목(성적 미확정)을 이수한 것으로 가정한 결과이며 현재 이수 상태가 아닙니다.
      </p>
    </section>
  );
}
