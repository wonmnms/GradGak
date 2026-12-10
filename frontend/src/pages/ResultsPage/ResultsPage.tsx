import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Button from '../../components/Button/Button';
import { api, ApiError, apiConfig, describeApiError } from '../../api';
import { useDraft } from '../../context/useDraft';
import { buildEvaluateRequest } from '../../context/evaluation';
import {
  defaultPlannedSemester,
  evaluateWithPlan,
  plannedCourseFromSuggestion,
} from '../../context/plan';
import type { Course } from '../../types/api';
import PlanComparisonView from './PlanComparisonView';
import RemainingSection from './RemainingSection';
import { ResultDetails, ResultNotices, ReviewNeeded, VerdictHero } from './ResultsView';
import { comparePlan } from './results.comparison';
import type { RemainingCourse } from './result.types';
import styles from './ResultsPage.module.css';

export default function ResultsPage() {
  const navigate = useNavigate();
  const { draft, result, simulation, transcript, setCourses, setResult } = useDraft();
  // 수강 예정 과목이 있으면 기본으로 수강 후 예상 결과를 보여 주고, 현재 상태로 바꿔 볼 수 있다.
  const [showCurrent, setShowCurrent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [planStatus, setPlanStatus] = useState('');
  const [planError, setPlanError] = useState<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const editCourses = () => navigate('/review');

  // 화면을 떠나면 진행 중인 재판정을 취소한다.
  useEffect(() => () => controllerRef.current?.abort(), []);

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

  const courses = transcript?.courses ?? [];

  // 과목 목록을 바꾼 뒤 현재 + 수강 예정 판정을 다시 받는다. 실패하면 목록도 바꾸지 않는다.
  async function reevaluate(next: Course[], done: string) {
    if (busy) return;
    const request = buildEvaluateRequest(draft, next);
    if (!request) {
      setPlanError('판정에 필요한 입력이 비어 있습니다. 검수 화면에서 확인해 주세요.');
      return;
    }
    const controller = new AbortController();
    controllerRef.current = controller;
    setBusy(true);
    setPlanError(null);
    setPlanStatus('다시 판정하고 있습니다…');
    try {
      const outcome = await evaluateWithPlan(api, request, { signal: controller.signal });
      setCourses(next);
      setResult(outcome.current, outcome.simulated);
      setShowCurrent(false);
      setPlanStatus(done);
    } catch (caught) {
      if (caught instanceof ApiError && caught.kind === 'aborted') return;
      const view = describeApiError(caught, 'evaluate');
      setPlanStatus('');
      setPlanError('다시 판정하지 못했습니다. ' + view.message);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  const addPlanned = (course: RemainingCourse, category: string) => {
    const planned = plannedCourseFromSuggestion(
      course,
      category,
      defaultPlannedSemester(courses) ?? undefined,
    );
    if (!planned) return;
    void reevaluate(
      [...courses, planned],
      `수강 예정에 추가했습니다: ${course.name} (이수구분 ${category})`,
    );
  };
  const removePlanned = (index: number) => {
    const name = courses[index]?.name ?? '';
    void reevaluate(
      courses.filter((_, i) => i !== index),
      `수강 예정에서 뺐습니다: ${name}`,
    );
  };

  const shown = simulation && !showCurrent ? simulation : result;
  return (
    <div className={styles.page}>
      <div className={styles.intro}>
        <p className={styles.eyebrow}>STEP 03 / 졸업요건 판정 결과</p>
        <h1>졸업까지 무엇이 남았을까요?</h1>
      </div>
      <aside className={styles.disclaimer} aria-label="판정 결과 안내">
        <p>
          <strong>공식 졸업 판정이 아닙니다.</strong> 일부 규칙 데이터는 사람이 공식 학사자료와
          대조하지 않고 AI 교차검증만 거쳤습니다. 최종 졸업 가능 여부는 학과(학부) 사무실 등 공식
          경로로 확인해 주세요.
        </p>
        {apiConfig.mode === 'mock' && (
          <p>
            지금은 가상 응답 모드입니다. 아래 학점·과목·요건은 화면 확인용 가상 값이며 실제
            졸업기준으로 계산한 결과가 아닙니다.
          </p>
        )}
      </aside>
      <VerdictHero result={result} simulation={simulation} courses={courses} />
      <ReviewNeeded result={result} courses={courses} onEdit={editCourses} />
      <RemainingSection
        result={simulation ?? result}
        simulated={simulation !== null}
        plan={{ courses, busy, onAdd: addPlanned, onRemove: removePlanned }}
        status={planStatus}
        error={planError}
      />
      {simulation && <PlanComparisonView comparison={comparePlan(result, simulation)} />}
      <div className={styles.detailsHead}>
        <h2>상세 결과</h2>
        <p className={styles.sectionLead}>
          {result.program_results.every((program) => program.program === 'general')
            ? '일반 선택자는 일반 프로그램 요건과 공통 요건을 충족해야 합니다.'
            : '공학 선택자는 공학·일반 프로그램 요건과 공통 요건을 모두 충족해야 합니다.'}
        </p>
        {simulation && (
          <div className={styles.viewToggle} role="group" aria-label="상세 결과 보기 선택">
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
        )}
      </div>
      <ResultDetails result={shown} />
      <ResultNotices result={shown} courses={courses} />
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
