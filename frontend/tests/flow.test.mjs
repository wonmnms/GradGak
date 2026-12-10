/* global Blob */
import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, toApiError } from '../src/api/errors.ts';
import { describeApiError } from '../src/api/errorMessages.ts';
import {
  buildMockEvaluation,
  createMockClient,
  MOCK_CATALOG,
  MOCK_COURSES,
} from '../src/api/mock.ts';
import {
  admissionYearOptions,
  buildEvaluateRequest,
  GRADE_OPTIONS,
  gradeOptionsFor,
  missingInputs,
} from '../src/context/evaluation.ts';
import {
  defaultPlannedSemester,
  evaluateWithPlan,
  findPlannedCourse,
  findSuggestion,
  hasPlannedCourses,
  isPlannedCourse,
  plannedCategoryFor,
  plannedCourseCode,
  plannedCourseFromSuggestion,
  suggestionFields,
} from '../src/context/plan.ts';
import { comparePlan } from '../src/pages/ResultsPage/results.comparison.ts';

const completeDraft = {
  admissionYear: 2024,
  program: 'engineering',
  subMajor: 'ai',
  thesisPassed: false,
  topcitTaken: true,
};

test('입력이 모두 있으면 api-spec 형식의 /evaluate 요청을 만든다', () => {
  const request = buildEvaluateRequest(completeDraft, MOCK_COURSES);
  assert.deepEqual(request, {
    admission_year: 2024,
    program: 'engineering',
    sub_major: 'ai',
    thesis_passed: false,
    topcit_taken: true,
    courses: MOCK_COURSES,
  });
  assert.notEqual(request.courses[0], MOCK_COURSES[0]);
  assert.deepEqual(missingInputs(completeDraft, MOCK_COURSES), []);
});

test('false는 미입력이 아니고, 빈 값이 하나라도 있으면 요청을 만들지 않는다', () => {
  const cases = [
    [{ admissionYear: null }, '입학년도'],
    [{ program: '' }, '프로그램'],
    [{ subMajor: '' }, '세부전공'],
    [{ thesisPassed: null }, "졸업논문(작품) '가' 판정"],
    [{ topcitTaken: null }, 'TOPCIT 응시 여부'],
  ];
  for (const [override, label] of cases) {
    const draft = { ...completeDraft, ...override };
    assert.equal(buildEvaluateRequest(draft, MOCK_COURSES), null);
    assert.deepEqual(missingInputs(draft, MOCK_COURSES), [label]);
  }
  assert.equal(buildEvaluateRequest(completeDraft, []), null);
  assert.deepEqual(missingInputs(completeDraft, []), ['이수과목']);
});

test('입학년도 선택지는 최근 연도부터이며 PDF에서 읽은 값을 잃지 않는다', () => {
  const years = admissionYearOptions(null, 2026);
  assert.equal(years[0], 2026);
  assert.ok(years.includes(2024));
  assert.deepEqual(
    [...years].sort((a, b) => b - a),
    years,
  );
  assert.ok(admissionYearOptions(2009, 2026).includes(2009));
  assert.equal(admissionYearOptions(2024, 2026).length, years.length);
});

test('성적 선택지는 목록에 없는 PDF 표기(예: 삭제 표시)를 보존한다', () => {
  assert.deepEqual(gradeOptionsFor(''), [...GRADE_OPTIONS]);
  assert.deepEqual(gradeOptionsFor('A0'), [...GRADE_OPTIONS]);
  assert.deepEqual(gradeOptionsFor('C+(삭제)'), ['C+(삭제)', ...GRADE_OPTIONS]);
});

test('업로드 에러는 api-spec의 code별로 다른 안내를 보여 준다', () => {
  const codes = ['NOT_PDF', 'NO_TEXT_LAYER', 'TABLE_NOT_FOUND', 'FILE_TOO_LARGE'];
  const messages = codes.map((code) => {
    const status = code === 'FILE_TOO_LARGE' ? 413 : 400;
    const view = describeApiError(
      toApiError(status, { detail: { code, message: '서버 문장' } }),
      'parse',
    );
    assert.notEqual(view.message, '서버 문장');
    assert.equal(view.retryable, false);
    return view.message;
  });
  assert.equal(new Set(messages).size, codes.length);
  const noText = describeApiError(
    new ApiError({ kind: 'http', status: 400, code: 'NO_TEXT_LAYER' }),
    'parse',
  );
  assert.match(noText.guide, /OCR/);
});

test('판정 에러는 api-spec의 code별 안내를 보여 준다', () => {
  const year = describeApiError(
    toApiError(400, { detail: { code: 'UNSUPPORTED_ADMISSION_YEAR', message: 'x' } }),
    'evaluate',
  );
  assert.match(year.guide, /2024학번/);
  const scope = describeApiError(
    toApiError(400, { detail: { code: 'UNSUPPORTED_SCOPE', message: 'x' } }),
    'evaluate',
  );
  assert.match(scope.message, /프로그램·세부전공/);
  const rule = describeApiError(
    toApiError(500, { detail: { code: 'INVALID_RULE_DATA', message: 'x' } }),
    'evaluate',
  );
  assert.match(rule.message, /졸업요건 데이터/);
  assert.equal(rule.retryable, true);
});

test('code가 없거나 모르는 응답은 기본 문장 또는 서버 문장으로 대체한다', () => {
  const generic = new ApiError({ kind: 'http' }).message;
  const plain500 = describeApiError(toApiError(500, null), 'parse');
  assert.equal(plain500.message, generic);
  assert.equal(plain500.retryable, true);

  const notFound = describeApiError(toApiError(404, { detail: 'Not Found' }), 'evaluate');
  assert.equal(notFound.message, generic);

  const unknown = describeApiError(
    toApiError(400, { detail: { code: 'NEW_CODE', message: '새 오류 문장' } }),
    'parse',
  );
  assert.equal(unknown.message, '새 오류 문장');

  const network = describeApiError(new ApiError({ kind: 'network' }), 'evaluate');
  assert.match(network.message, /서버에 연결할 수 없습니다/);
  assert.equal(network.retryable, true);

  const validation = describeApiError(
    toApiError(422, { detail: [{ loc: ['body', 'program'], msg: 'bad', type: 'enum' }] }),
    'evaluate',
  );
  assert.match(validation.message, /bad/);

  const other = describeApiError(new Error('boom'), 'parse');
  assert.equal(other.guide, null);
  assert.ok(other.message);
});

test('mock 모드에서도 업로드 → 판정 흐름이 공통 클라이언트로 동작한다', async () => {
  const client = createMockClient();
  const parsed = await client.parseTranscript(new Blob(['%PDF-1.7 mock']));
  const request = buildEvaluateRequest(
    { ...completeDraft, admissionYear: parsed.admission_year },
    parsed.courses,
  );
  const result = await client.evaluate(request);
  assert.deepEqual(result, buildMockEvaluation(request));

  await assert.rejects(client.parseTranscript(new Blob(['not pdf'])), (error) => {
    assert.match(describeApiError(error, 'parse').message, /열 수 없는 파일/);
    return true;
  });
  await assert.rejects(client.evaluate({ ...request, admission_year: 2023 }), (error) => {
    assert.match(describeApiError(error, 'evaluate').guide, /2024학번/);
    return true;
  });
});

// ── 수강 예정 과목 시뮬레이션 ─────────────────────────
test('성적이 없거나 빈 과목만 수강 예정으로 본다', () => {
  assert.equal(isPlannedCourse({ grade: null }), true);
  assert.equal(isPlannedCourse({ grade: '  ' }), true);
  for (const grade of ['A0', 'F', 'NP', 'C+(삭제)'])
    assert.equal(isPlannedCourse({ grade }), false);
  assert.equal(hasPlannedCourses([{ grade: 'A0' }, { grade: null }]), true);
  assert.equal(hasPlannedCourses([{ grade: 'A0' }]), false);
  assert.equal(hasPlannedCourses([]), false);
});

test('자동완성 과목을 고르면 KLAS 학정번호 형식의 학수번호와 학점을 채운다', () => {
  const [withNumber, , withoutNumber] = MOCK_CATALOG;
  assert.equal(findSuggestion(MOCK_CATALOG, ` ${withNumber.name} `), withNumber);
  assert.equal(findSuggestion(MOCK_CATALOG, '없는 과목'), null);
  const fields = suggestionFields(withNumber);
  assert.deepEqual(fields, {
    name: withNumber.name,
    course_code: '0000-0-9001-00',
    credits: 3,
  });
  // 서버 매칭 형식: 학과코드(4)-난이도(1)-과목번호(4)-분반(2)
  assert.match(fields.course_code, /^[0-9A-Za-z]{4}-[0-9A-Za-z]-9001-[0-9A-Za-z]{2}$/);
  assert.equal(suggestionFields(withoutNumber).course_code, null);
  assert.equal(plannedCourseCode('Z901'), '0000-0-Z901-00');
});

test('추천 과목의 이수구분은 추천이 나온 영역으로 정하고, 교필 과목은 전선으로 넣지 않는다', () => {
  assert.equal(plannedCategoryFor('engineering_subject', '자료구조'), '전선');
  assert.equal(plannedCategoryFor('engineering_design', '공학설계입문'), '전선');
  for (const id of ['basic_math_science', 'basic_math', 'basic_science'])
    assert.equal(plannedCategoryFor(id, '미적분학1'), '교선');
  assert.equal(plannedCategoryFor('engineering_subject', 'C프로그래밍'), '교필');
  assert.equal(plannedCategoryFor('engineering_subject', ' 스마트사회와인공지능 '), '교필');
  // 모르는 영역은 추측하지 않는다
  assert.equal(plannedCategoryFor('major_required', '자료구조'), null);
});

test('추천 과목을 검수 화면과 같은 형식의 수강 예정 행으로 만든다', () => {
  const suggestion = {
    name: '자료구조',
    course_numbers: ['1234', '5678'],
    credits: 3,
    counted_credits: null,
  };
  assert.deepEqual(plannedCourseFromSuggestion(suggestion, '전선', { year: 2026, term: '1' }), {
    year: 2026,
    term: '1',
    course_code: '0000-0-1234-00',
    name: '자료구조',
    category: '전선',
    credits: 3,
    grade: null,
    is_retake: false,
  });
  assert.equal(
    plannedCourseFromSuggestion({ ...suggestion, course_numbers: [] }, '전선', {
      year: 2026,
      term: '1',
    }).course_code,
    null,
  );
  // 학점을 모르면 만들지 않는다
  assert.equal(plannedCourseFromSuggestion({ ...suggestion, credits: null }, '전선'), null);
});

test('추천 과목과 같은 수강 예정 행은 과목번호나 과목명으로 찾고, 성적이 있는 행은 건너뛴다', () => {
  const suggestion = { name: '자료구조', course_numbers: ['1234'] };
  const done = { ...MOCK_COURSES[0], name: '자료구조', grade: 'A0', course_code: null };
  const byNumber = { ...done, name: '자료구조(영어)', grade: null, course_code: '0000-0-1234-00' };
  const byName = { ...done, grade: null, course_code: null };
  assert.equal(findPlannedCourse([done], suggestion), -1);
  assert.equal(findPlannedCourse([done, byNumber], suggestion), 1);
  assert.equal(findPlannedCourse([done, byName], suggestion), 1);
  assert.equal(findPlannedCourse([], suggestion), -1);
});

test('수강 예정 과목이 없으면 /evaluate를 한 번만, include_planned 없이 호출한다', async () => {
  const calls = [];
  const client = {
    async evaluate(request) {
      calls.push(request);
      return buildMockEvaluation(request);
    },
  };
  const courses = MOCK_COURSES.filter((course) => course.grade !== null);
  const outcome = await evaluateWithPlan(client, buildEvaluateRequest(completeDraft, courses));
  assert.equal(calls.length, 1);
  assert.equal('include_planned' in calls[0], false);
  assert.equal(outcome.simulated, null);
});

test('mock 모드: 수강 예정 과목을 추가하면 현재·시뮬레이션 결과를 함께 받아 비교한다', async () => {
  const client = createMockClient();
  const parsed = await client.parseTranscript(new Blob(['%PDF-1.7 mock']));
  const catalog = await client.listCourses({
    admission_year: 2024,
    program: 'engineering',
    sub_major: 'ai',
  });
  const fields = suggestionFields(findSuggestion(catalog, '가상과목 E'));
  const planned = {
    year: 2026,
    term: '1',
    ...fields,
    category: '전선',
    grade: null,
    is_retake: false,
  };
  const courses = [...parsed.courses, planned];
  const request = buildEvaluateRequest(completeDraft, courses);
  const { current, simulated } = await evaluateWithPlan(client, request);

  assert.equal(current.planned_included, false);
  assert.equal(simulated.planned_included, true);
  assert.match(simulated.warnings[0], /시뮬레이션/);
  // 수강 예정 과목(MOCK_COURSES의 가상과목 D 3학점 + 가상과목 E 3학점)이 시뮬레이션에서만 들어간다.
  const before = current.program_results[0].total.earned;
  assert.equal(simulated.program_results[0].total.earned, before + 6);
  const plannedIndex = courses.length - 1;
  assert.ok(current.excluded_courses.some((notice) => notice.index === plannedIndex));
  assert.ok(simulated.excluded_courses.every((notice) => notice.index !== plannedIndex));

  const comparison = comparePlan(current, simulated);
  assert.deepEqual(
    comparison.programs.map((program) => program.program),
    ['engineering', 'general'],
  );
  const total = comparison.programs[0].rows[0];
  assert.deepEqual([total.id, total.before, total.after], ['total', before, before + 6]);

  await assert.rejects(
    client.listCourses({ admission_year: 2023, program: 'general', sub_major: 'ai' }),
    (error) => error.code === 'UNSUPPORTED_ADMISSION_YEAR',
  );
});

test('시뮬레이션 요청 하나라도 실패하면 결과를 일부만 돌려주지 않는다', async () => {
  const client = {
    async evaluate(request) {
      if (request.include_planned) throw new ApiError({ kind: 'network' });
      return buildMockEvaluation(request);
    },
  };
  await assert.rejects(
    evaluateWithPlan(client, buildEvaluateRequest(completeDraft, MOCK_COURSES)),
    (error) => error instanceof ApiError && error.kind === 'network',
  );
});

test('수강 예정 기본 학기: 성적이 빈 가장 늦은 정규 학기, 없으면 마지막 정규 학기의 다음', () => {
  const row = (year, term, grade) => ({ year, term, grade });
  // 빈 학기가 있으면 그중 가장 늦은 학기(성적 있는 행이 섞인 학기는 제외)
  assert.deepEqual(
    defaultPlannedSemester([
      row(2025, '1', 'A'),
      row(2025, '2', null),
      row(2026, '1', null),
      row(2026, '1', 'B'),
    ]),
    { year: 2025, term: '2' },
  );
  // 빈 학기가 없으면 마지막 정규 학기의 다음 학기. 계절학기는 건너뛴다
  assert.deepEqual(defaultPlannedSemester([row(2025, '1', 'A'), row(2025, 'winter', 'A')]), {
    year: 2025,
    term: '2',
  });
  assert.deepEqual(defaultPlannedSemester([row(2025, '2', 'A'), row(2025, 'summer', null)]), {
    year: 2026,
    term: '1',
  });
  // 정규 학기가 없으면 null
  assert.equal(defaultPlannedSemester([]), null);
  assert.equal(defaultPlannedSemester([row(2025, 'summer', 'A')]), null);
});
