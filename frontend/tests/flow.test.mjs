/* global Blob */
import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, toApiError } from '../src/api/errors.ts';
import { describeApiError } from '../src/api/errorMessages.ts';
import { buildMockEvaluation, createMockClient, MOCK_COURSES } from '../src/api/mock.ts';
import {
  admissionYearOptions,
  buildEvaluateRequest,
  GRADE_OPTIONS,
  gradeOptionsFor,
  missingInputs,
} from '../src/context/evaluation.ts';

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
