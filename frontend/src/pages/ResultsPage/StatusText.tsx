import { statusGlyphs, statusLabels } from './results.presentation';
import type { ResultStatus } from './result.types';
import styles from './ResultsPage.module.css';

/** 상태를 색과 함께 기호·글자로 보여 준다(색만으로 구분하지 않음). null은 값 없음(—) */
export function StatusText({ status }: { status: ResultStatus | null }) {
  if (status === null) return <span className={styles.detail}>—</span>;
  return (
    <span className={styles.status + ' ' + styles[status]}>
      <span aria-hidden="true">{statusGlyphs[status]} </span>
      {statusLabels[status]}
    </span>
  );
}

/** 테두리가 있는 상태 표시 */
export function StatusBadge({ status }: { status: ResultStatus }) {
  return (
    <span className={styles.badge + ' ' + styles[status]}>
      <span aria-hidden="true">{statusGlyphs[status]} </span>
      {statusLabels[status]}
    </span>
  );
}
