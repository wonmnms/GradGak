import { formatCredit } from './results.presentation';
import type { PlanComparison } from './results.comparison';
import type { Program } from './result.types';
import { StatusText } from './StatusText';
import styles from './ResultsPage.module.css';

const programTitles: Record<Program, string> = {
  engineering: '공학 프로그램',
  general: '일반 프로그램',
};

/** 현재 이수 상태와 수강 예정 과목을 반영한 결과를 간단히 비교한다. */
export default function PlanComparisonView({ comparison }: { comparison: PlanComparison }) {
  return (
    <section className={styles.section} aria-labelledby="plan-comparison-title">
      <h2 id="plan-comparison-title">수강 예정 과목을 들으면 이렇게 바뀝니다</h2>
      {comparison.newlyMet.length > 0 ? (
        <p className={styles.newlyMet}>
          <span aria-hidden="true">✓ </span>
          충족으로 바뀌는 요건: {comparison.newlyMet.join(', ')}
        </p>
      ) : (
        <p className={styles.sectionLead}>미충족에서 충족으로 바뀌는 요건은 없습니다.</p>
      )}
      <div className={styles.comparisonGrid}>
        {comparison.programs.map((program) => (
          <div key={program.program} className={styles.card}>
            <div className={styles.cardHeader}>
              <h3>{programTitles[program.program]}</h3>
              <span>
                <StatusText status={program.beforeStatus} /> →{' '}
                <StatusText status={program.afterStatus} />
              </span>
            </div>
            <div className={styles.tableScroll}>
              <table className={styles.creditTable}>
                <caption>이수 / 요구 학점</caption>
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
                        {row.becameMet && <span className={styles.reason}>충족으로 바뀜</span>}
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
            </div>
          </div>
        ))}
      </div>
      <p className={styles.hint}>
        수강 예정 과목(성적 미확정)을 이수한 것으로 가정한 결과이며 현재 이수 상태가 아닙니다.
      </p>
    </section>
  );
}
