import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import Button from '../../components/Button/Button';
import { api, ApiError, describeApiError } from '../../api';
import type { ErrorView } from '../../api';
import { useDraft } from '../../context/useDraft';
import { parseProgram, parseSubMajor } from '../../context/program';
import {
  SUPPORTED_ADMISSION_YEARS,
  admissionYearOptions,
  buildEvaluateRequest,
  gradeOptionsFor,
  missingInputs,
} from '../../context/evaluation';
import {
  CATEGORY_OPTIONS,
  defaultPlannedSemester,
  evaluateWithPlan,
  findSuggestion,
  hasPlannedCourses,
  isPlannedCourse,
  suggestionFields,
} from '../../context/plan';
import type { CatalogCourseItem, Course } from '../../types/api';
import styles from './ReviewPage.module.css';

type CourseForm = {
  year: string;
  term: Course['term'];
  course_code: string;
  name: string;
  category: string;
  credits: string;
  grade: string;
  is_retake: boolean;
};

type SuggestionState =
  | { status: 'idle' | 'loading' | 'error' }
  | { status: 'ready'; key: string; items: CatalogCourseItem[] };

function toForm(course?: Course, defaultYear = 2024): CourseForm {
  return {
    year: String(course?.year ?? defaultYear),
    term: course?.term ?? '1',
    course_code: course?.course_code ?? '',
    name: course?.name ?? '',
    category: course?.category ?? '',
    credits: String(course?.credits ?? 3),
    grade: course?.grade ?? '',
    is_retake: course?.is_retake ?? false,
  };
}

function validate(form: CourseForm): string | null {
  const year = Number(form.year);
  const credits = Number(form.credits);
  if (!Number.isInteger(year) || year < 1900 || year > 2199)
    return '수강 연도를 1900~2199 사이의 정수로 입력해 주세요.';
  if (!form.name.trim()) return '과목명을 입력해 주세요.';
  if (!form.category.trim()) return '이수구분을 입력해 주세요.';
  if (!form.credits.trim() || !Number.isFinite(credits) || credits < 0)
    return '학점은 0 이상의 숫자로 입력해 주세요.';
  return null;
}

function parseBoolean(value: string): boolean | null {
  if (value === 'true') return true;
  if (value === 'false') return false;
  return null;
}

function booleanValue(value: boolean | null): string {
  return value === null ? '' : String(value);
}

export default function ReviewPage() {
  const navigate = useNavigate();
  const { transcript, setCourses, draft, setDraftField, setResult } = useDraft();
  const [editIndex, setEditIndex] = useState<number | null>(null);
  const [form, setForm] = useState<CourseForm>(toForm());
  const [formError, setFormError] = useState('');
  const [plannedMode, setPlannedMode] = useState(false);
  const [suggestions, setSuggestions] = useState<SuggestionState>({ status: 'idle' });
  const suggestionControllerRef = useRef<AbortController | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [evaluateError, setEvaluateError] = useState<ErrorView | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  // 편집창이 열리면 긴 목록 아래에 있어도 보이도록 스크롤하고 과목명 입력에 포커스를 준다.
  const editorRef = useRef<HTMLElement | null>(null);
  const nameInputRef = useRef<HTMLInputElement | null>(null);
  // 같은 버튼을 다시 눌러도 다시 이동하도록 열 때마다 올리는 카운터를 의존값으로 쓴다.
  const [editorOpenCount, setEditorOpenCount] = useState(0);
  useEffect(() => {
    if (editorOpenCount === 0) return;
    editorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    nameInputRef.current?.focus({ preventScroll: true });
  }, [editorOpenCount]);

  // 화면을 떠나면 진행 중인 판정·과목 목록 요청을 취소한다.
  useEffect(
    () => () => {
      controllerRef.current?.abort();
      suggestionControllerRef.current?.abort();
    },
    [],
  );

  if (!transcript) {
    return (
      <div className={styles.page}>
        <p className={styles.eyebrow}>STEP 02 / 이수과목 검수</p>
        <h1>이수내역 검수·수정</h1>
        <section className={styles.card}>
          <h2>업로드한 이수내역이 없습니다.</h2>
          <p className={styles.muted}>
            이수내역은 브라우저 메모리에만 보관되며 새로고침하면 초기화됩니다.
          </p>
          <Button onClick={() => navigate('/upload')}>파일 업로드하러 가기</Button>
        </section>
      </div>
    );
  }

  const courses = transcript.courses;
  const updateForm = <K extends keyof CourseForm>(key: K, value: CourseForm[K]) =>
    setForm((before) => ({ ...before, [key]: value }));

  function saveCourse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const error = validate(form);

    if (!transcript) return;

    if (error) {
      setFormError(error);
      return;
    }
    const next: Course = {
      year: Number(form.year),
      term: form.term,
      course_code: form.course_code.trim() || null,
      name: form.name.trim(),
      category: form.category.trim(),
      credits: Number(form.credits),
      grade: form.grade.trim() || null,
      is_retake: form.is_retake,
    };
    const list = [...courses];
    if (editIndex === -1) list.push(next);
    else if (editIndex !== null) list[editIndex] = next;
    setCourses(list);
    setEditIndex(null);
    setFormError('');
  }

  const openEditor = (index: number) => {
    setEditIndex(index);
    setPlannedMode(false);
    setForm(toForm(index === -1 ? undefined : courses[index]));
    setFormError('');
    setEditorOpenCount((count) => count + 1);
  };

  const suggestionScope =
    draft.admissionYear !== null && draft.program !== '' && draft.subMajor !== ''
      ? {
          admission_year: draft.admissionYear,
          program: draft.program,
          sub_major: draft.subMajor,
        }
      : null;
  const suggestionKey = suggestionScope
    ? `${suggestionScope.admission_year}-${suggestionScope.program}-${suggestionScope.sub_major}`
    : '';
  const suggestionItems =
    suggestions.status === 'ready' && suggestions.key === suggestionKey ? suggestions.items : [];

  async function loadSuggestions() {
    if (!suggestionScope) return;
    if (suggestions.status === 'ready' && suggestions.key === suggestionKey) return;
    suggestionControllerRef.current?.abort();
    const controller = new AbortController();
    suggestionControllerRef.current = controller;
    setSuggestions({ status: 'loading' });
    try {
      const items = await api.listCourses(suggestionScope, { signal: controller.signal });
      setSuggestions({ status: 'ready', key: suggestionKey, items });
    } catch (caught) {
      if (caught instanceof ApiError && caught.kind === 'aborted') return;
      setSuggestions({ status: 'error' });
    }
  }

  // 수강 예정 과목: 성적 미확정(null)으로 추가하고, 과목명 자동완성을 불러온다.
  const openPlannedEditor = () => {
    setEditIndex(-1);
    setPlannedMode(true);
    const semester = defaultPlannedSemester(courses);
    setForm({
      ...toForm(undefined, semester?.year ?? new Date().getFullYear()),
      term: semester?.term ?? '1',
      category: '',
      grade: '',
    });
    setFormError('');
    setEditorOpenCount((count) => count + 1);
    void loadSuggestions();
  };

  const changeName = (name: string) => {
    const item = findSuggestion(suggestionItems, name);
    if (!item) {
      updateForm('name', name);
      return;
    }
    const fields = suggestionFields(item);
    setForm((before) => ({
      ...before,
      name: fields.name,
      course_code: fields.course_code ?? '',
      credits: fields.credits === null ? before.credits : String(fields.credits),
    }));
  };
  const totalCredits = courses.reduce((sum, c) => sum + c.credits, 0);
  const plannedCount = courses.filter(isPlannedCourse).length;
  const missing = missingInputs(draft, courses);
  const request = buildEvaluateRequest(draft, courses);
  const yearOptions = admissionYearOptions(transcript.admission_year);
  const unsupportedYear =
    draft.admissionYear !== null && !SUPPORTED_ADMISSION_YEARS.includes(draft.admissionYear);

  async function evaluate() {
    if (!request || evaluating) return;
    const controller = new AbortController();
    controllerRef.current = controller;
    setEvaluating(true);
    setEvaluateError(null);
    try {
      // 수강 예정 과목이 있으면 현재 상태와 시뮬레이션을 함께 판정한다.
      const outcome = await evaluateWithPlan(api, request, { signal: controller.signal });
      setResult(outcome.current, outcome.simulated);
      navigate('/results');
    } catch (caught) {
      if (caught instanceof ApiError && caught.kind === 'aborted') return;
      setEvaluateError(describeApiError(caught, 'evaluate'));
    } finally {
      if (!controller.signal.aborted) setEvaluating(false);
    }
  }

  return (
    <div className={styles.page}>
      <p className={styles.eyebrow}>STEP 02 / 이수과목 검수</p>
      <h1>이수내역 검수·수정</h1>
      <p className={styles.lead}>
        먼저 졸업요건 확인 정보를 고르고, 파일에서 읽은 과목이 맞는지 확인해 주세요. 잘못 읽은
        과목은 고치거나 직접 추가할 수 있습니다.
      </p>
      {transcript.parse_warnings.length > 0 && (
        <section className={styles.warnings} aria-label="파싱 경고" role="status">
          <strong>확인이 필요한 항목 {transcript.parse_warnings.length}개</strong>
          <ul>
            {transcript.parse_warnings.map((w, i) => (
              <li key={`${w.row}-${i}`}>
                PDF 표 {w.row}행: {w.message}
              </li>
            ))}
          </ul>
          <p>
            파싱 경고의 행 번호는 PDF 원본 표 기준이며, 아래 목록의 행 번호와 같지 않을 수 있습니다.
          </p>
        </section>
      )}
      <section
        className={styles.card + ' ' + styles.inputsCard}
        aria-labelledby="requirement-heading"
      >
        <h2 id="requirement-heading">1. 졸업요건 확인 정보</h2>
        <p className={styles.muted}>성적 파일에 없는 정보라 직접 골라야 합니다.</p>
        <div className={styles.editor}>
          <label>
            입학년도
            <select
              value={draft.admissionYear ?? ''}
              onChange={(e) =>
                setDraftField('admissionYear', e.target.value ? Number(e.target.value) : null)
              }
            >
              <option value="">선택하세요</option>
              {yearOptions.map((year) => (
                <option key={year} value={year}>
                  {year}학번
                </option>
              ))}
            </select>
          </label>
          <label>
            프로그램
            <select
              value={draft.program}
              onChange={(e) => setDraftField('program', parseProgram(e.target.value) ?? '')}
            >
              <option value="">선택하세요</option>
              <option value="engineering">공학</option>
              <option value="general">일반</option>
            </select>
          </label>
          <label>
            세부전공
            <select
              value={draft.subMajor}
              onChange={(e) => setDraftField('subMajor', parseSubMajor(e.target.value) ?? '')}
            >
              <option value="">선택하세요</option>
              <option value="software">소프트웨어전공</option>
              <option value="ai">인공지능전공</option>
            </select>
          </label>
          <label>
            졸업논문(작품) '가' 판정
            <select
              value={booleanValue(draft.thesisPassed)}
              onChange={(e) => setDraftField('thesisPassed', parseBoolean(e.target.value))}
            >
              <option value="">선택하세요</option>
              <option value="true">받음</option>
              <option value="false">받지 않음</option>
            </select>
          </label>
          <label>
            TOPCIT 응시 여부
            <select
              value={booleanValue(draft.topcitTaken)}
              onChange={(e) => setDraftField('topcitTaken', parseBoolean(e.target.value))}
            >
              <option value="">선택하세요</option>
              <option value="true">응시함</option>
              <option value="false">응시하지 않음</option>
            </select>
          </label>
        </div>
        <p className={styles.hint}>
          {transcript.admission_year === null
            ? '파일에서 입학년도를 읽지 못했습니다. 직접 선택해 주세요. '
            : ''}
          입학 시 기본값은 공학프로그램이며, 공학을 선택하면 공학·일반 요건을 함께 판정합니다.
          {unsupportedYear && ' 현재는 2024학번 졸업요건만 판정할 수 있습니다.'}
        </p>
      </section>
      <section className={styles.card} aria-labelledby="course-heading">
        <div className={styles.header}>
          <div>
            <h2 id="course-heading">2. 이수과목 확인</h2>
            <p className={styles.muted}>
              {courses.length}과목 · 합계 {totalCredits}학점 (취득 인정 학점이 아닌 단순 합계)
              {plannedCount > 0 && ` · 수강 예정 ${plannedCount}과목`}
            </p>
          </div>
          <div className={styles.headerActions}>
            <Button variant="secondary" onClick={() => openEditor(-1)}>
              + 과목 추가
            </Button>
            <Button onClick={openPlannedEditor}>+ 수강 예정 과목 추가</Button>
          </div>
        </div>
        <p className={styles.hint}>
          성적이 미확정인 과목은 수강 예정으로 봅니다. 수강 예정 과목이 있으면 결과 화면에서 현재
          상태와 수강 후 예상 결과를 비교해 보여 줍니다.
        </p>
        {courses.length === 0 ? (
          <p className={styles.muted}>
            추출된 과목이 없습니다. 파일이 올바른지 확인하고 필요한 과목을 직접 추가해 주세요.
          </p>
        ) : (
          <div className={styles.tableScroll}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">연도·학기</th>
                  <th scope="col">과목명</th>
                  <th scope="col">이수구분</th>
                  <th scope="col">학점</th>
                  <th scope="col">성적</th>
                  <th scope="col">관리</th>
                </tr>
              </thead>
              <tbody>
                {courses.map((c, i) => (
                  <tr
                    key={`${c.year}-${c.term}-${c.course_code ?? c.name}-${i}`}
                    className={isPlannedCourse(c) ? styles.plannedRow : undefined}
                  >
                    <td>
                      {c.year} ·{' '}
                      {c.term === '1'
                        ? '1학기'
                        : c.term === '2'
                          ? '2학기'
                          : c.term === 'summer'
                            ? '여름'
                            : '겨울'}
                    </td>
                    <td>
                      <strong>{c.name}</strong>
                      {c.is_retake && <span className={styles.retake}> 재수강</span>}
                      {isPlannedCourse(c) && <span className={styles.plannedTag}>수강 예정</span>}
                      {c.course_code && <small>{c.course_code}</small>}
                    </td>
                    <td>{c.category}</td>
                    <td>{c.credits}</td>
                    <td>{c.grade ?? '미확정'}</td>
                    <td className={styles.rowActions}>
                      <button type="button" onClick={() => openEditor(i)}>
                        수정
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          if (window.confirm(`'${c.name}' 과목을 삭제할까요?`)) {
                            setCourses(courses.filter((_, idx) => idx !== i));
                            setEditIndex(null);
                          }
                        }}
                      >
                        삭제
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editIndex !== null && (
        <section className={styles.card} aria-label="과목 편집" ref={editorRef}>
          <h2>
            {editIndex === -1 ? (plannedMode ? '수강 예정 과목 추가' : '과목 추가') : '과목 수정'}
          </h2>
          {plannedMode && (
            <p className={styles.hint}>
              {suggestionScope === null
                ? '위쪽 졸업요건 확인 정보에서 입학년도·프로그램·세부전공을 고르면 과목명 자동완성을 쓸 수 있습니다. 과목명·학점은 직접 입력해도 됩니다.'
                : suggestions.status === 'loading'
                  ? '과목 목록을 불러오는 중입니다…'
                  : suggestions.status === 'error'
                    ? '과목 목록을 불러오지 못했습니다. 과목명·학점을 직접 입력해 주세요.'
                    : '과목명을 입력하면 과목 목록에서 고를 수 있습니다. 고르면 학수번호와 학점이 채워집니다.'}
            </p>
          )}
          <form onSubmit={saveCourse} className={styles.editor}>
            <label>
              수강 연도
              <input
                type="number"
                min="1900"
                max="2199"
                value={form.year}
                onChange={(e) => updateForm('year', e.target.value)}
                required
              />
            </label>
            <label>
              학기
              <select
                value={form.term}
                onChange={(e) => updateForm('term', e.target.value as Course['term'])}
              >
                <option value="1">1학기</option>
                <option value="2">2학기</option>
                <option value="summer">여름학기</option>
                <option value="winter">겨울학기</option>
              </select>
            </label>
            <label>
              과목명
              <input
                ref={nameInputRef}
                value={form.name}
                onChange={(e) => changeName(e.target.value)}
                list={suggestionItems.length > 0 ? 'course-suggestions' : undefined}
                autoComplete="off"
                required
              />
              {suggestionItems.length > 0 && (
                <datalist id="course-suggestions">
                  {suggestionItems.map((item, index) => (
                    <option key={`${item.name}-${index}`} value={item.name}>
                      {[
                        item.course_numbers.join('·'),
                        item.credits === null ? '' : `${item.credits}학점`,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </option>
                  ))}
                </datalist>
              )}
            </label>
            <label>
              학수번호 (선택)
              <input
                value={form.course_code}
                onChange={(e) => updateForm('course_code', e.target.value)}
              />
            </label>
            <label>
              이수구분
              <input
                value={form.category}
                onChange={(e) => updateForm('category', e.target.value)}
                list="category-options"
                placeholder="예: 전필, 전선, 교필, 교선"
                required
              />
              <datalist id="category-options">
                {CATEGORY_OPTIONS.map((option) => (
                  <option key={option} value={option} />
                ))}
              </datalist>
              {plannedMode && (
                <span className={styles.fieldHint}>
                  이수구분에 따라 학점이 들어가는 영역(전공·교양 등)이 정해집니다.
                </span>
              )}
            </label>
            <label>
              학점
              <input
                type="number"
                min="0"
                step="any"
                value={form.credits}
                onChange={(e) => updateForm('credits', e.target.value)}
                required
              />
            </label>
            <label>
              성적
              <select value={form.grade} onChange={(e) => updateForm('grade', e.target.value)}>
                <option value="">미확정 (수강 중·수강 예정)</option>
                {gradeOptionsFor(form.grade).map((grade) => (
                  <option key={grade} value={grade}>
                    {grade}
                  </option>
                ))}
              </select>
            </label>
            <label className={styles.checkbox}>
              <input
                type="checkbox"
                checked={form.is_retake}
                onChange={(e) => updateForm('is_retake', e.target.checked)}
              />{' '}
              재수강 과목
            </label>
            {formError && (
              <p className={styles.fieldError} role="alert">
                {formError}
              </p>
            )}
            <div className={styles.editorButtons}>
              <Button type="submit">저장</Button>
              <Button variant="secondary" onClick={() => setEditIndex(null)}>
                취소
              </Button>
            </div>
          </form>
        </section>
      )}
      <div className={styles.back}>
        <Button variant="secondary" onClick={() => navigate('/upload')}>
          ← 다시 업로드
        </Button>
      </div>
      {/* 긴 과목 목록을 내려가도 판정 버튼이 보이도록 화면 아래에 붙여 둔다 */}
      <div className={styles.actionBar}>
        <div className={styles.next}>
          <p className={request ? styles.ready : styles.missing} aria-live="polite">
            {evaluating
              ? hasPlannedCourses(courses)
                ? '현재 상태와 수강 예정 과목 반영 결과를 판정하고 있습니다…'
                : '졸업요건을 판정하고 있습니다…'
              : request
                ? '✓ 입력이 준비되었습니다. 판정 후에도 돌아와 고칠 수 있습니다.'
                : `! 아직 고르지 않은 항목: ${missing.join(', ')}`}
          </p>
          <Button onClick={evaluate} disabled={!request || evaluating}>
            {evaluating ? '판정 중…' : '졸업요건 판정하기 →'}
          </Button>
          {evaluateError && (
            <div className={styles.evaluateError} role="alert">
              <strong>판정 실패</strong>
              <p>{evaluateError.message}</p>
              {evaluateError.guide && <p>{evaluateError.guide}</p>}
              {evaluateError.retryable && <p>잠시 후 다시 시도해 주세요.</p>}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
