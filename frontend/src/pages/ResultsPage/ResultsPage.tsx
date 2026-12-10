import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Button from '../../components/Button/Button';
import { apiConfig } from '../../api';
import { useDraft } from '../../context/useDraft';
import PlanComparisonView from './PlanComparisonView';
import ResultsView from './ResultsView';
import { comparePlan } from './results.comparison';
import styles from './ResultsPage.module.css';

export default function ResultsPage() {
  const navigate = useNavigate();
  const { result, simulation, transcript } = useDraft();
  // 수강 예정 과목이 있으면 기본으로 수강 후 예상 결과를 보여 주고, 현재 상태로 바꿔 볼 수 있다.
  const [showCurrent, setShowCurrent] = useState(false);
  const editCourses = () => navigate('/review');

  if (!result) {
    return (
      <div className={styles.page}>
        <div className={styles.intro}>
          <p className={styles.eyebrow}>STEP 03 / 졸업요건 판정 결과</p>
          <h1>아직 판정 결과가 없습니다</h1>
          <p className={styles.description}>
            {transcript
              ? '검수 화면에서 입력을 확인한 뒤 졸업요건 판정을 실행해 주세요. 입력을 수정하면 이전 결과는 지워집니다.'
              : '성적 파일을 먼저 업로드해 주세요. 결과는 브라우저 메모리에만 보관되며 새로고침하면 초기화됩니다.'}
          </p>
        </div>
        <Button onClick={() => navigate(transcript ? '/review' : '/upload')}>
          {transcript ? '검수 화면으로 가기' : '파일 업로드하러 가기'}
        </Button>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <div className={styles.intro}>
        <p className={styles.eyebrow}>STEP 03 / 졸업요건 판정 결과</p>
        <h1>졸업까지 무엇이 남았을까요?</h1>
        <p className={styles.description}>부족한 학점과 아직 충족하지 못한 요건을 확인하세요.</p>
      </div>
      <aside className={styles.demoNotice} aria-label="판정 결과 안내">
        <strong>공식 졸업 판정이 아닙니다</strong>
        <p>
          일부 졸업요건 규칙 데이터는 공식 학사자료와 사람이 대조하지 않고 AI 교차검증만 거친
          상태입니다. 이 결과는 참고용이며 학교의 공식 졸업 판정을 대신하지 않습니다. 최종 졸업 가능
          여부는 학과(학부) 사무실 등 공식 경로로 확인해 주세요.
        </p>
        {apiConfig.mode === 'mock' && (
          <p>
            지금은 가상 응답 모드입니다. 아래 학점·과목·요건은 화면 확인용 가상 값이며 실제
            졸업기준으로 계산한 결과가 아닙니다.
          </p>
        )}
      </aside>
      <p className={styles.hint}>
        {result.program_results.every((program) => program.program === 'general')
          ? '일반 선택자는 일반 프로그램 요건과 공통 요건을 충족해야 합니다.'
          : '공학 선택자는 공학·일반 프로그램 요건과 공통 요건을 모두 충족해야 합니다.'}
      </p>
      {simulation && (
        <>
          <PlanComparisonView comparison={comparePlan(result, simulation)} />
          <div className={styles.viewToggle} role="group" aria-label="상세 결과 보기 선택">
            <p>아래 상세 결과:</p>
            <Button
              variant={showCurrent ? 'secondary' : 'primary'}
              aria-pressed={!showCurrent}
              onClick={() => setShowCurrent(false)}
            >
              수강 후 예상 결과
            </Button>
            <Button
              variant={showCurrent ? 'primary' : 'secondary'}
              aria-pressed={showCurrent}
              onClick={() => setShowCurrent(true)}
            >
              현재 이수 상태
            </Button>
          </div>
        </>
      )}
      <ResultsView
        result={simulation && !showCurrent ? simulation : result}
        courses={transcript?.courses ?? []}
        onEdit={editCourses}
      />
      <div className={styles.actions}>
        <div>
          <h2>이수내역이 다르게 보이나요?</h2>
          <p>검수 화면으로 돌아가 과목과 입력값을 수정한 뒤 다시 판정할 수 있어요.</p>
        </div>
        <Button onClick={editCourses}>이수내역 수정 후 재판정</Button>
      </div>
    </div>
  );
}
