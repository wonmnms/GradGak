import test from 'node:test';
import assert from 'node:assert/strict';
import { parseProgram, parseSubMajor } from '../src/context/program.ts';
import { combineStatus, getMockResults } from '../src/pages/ResultsPage/results.mock.ts';
import { comparePlan } from '../src/pages/ResultsPage/results.comparison.ts';
import {
  creditProgress,
  formatCredit,
  getResultSummary,
  isSingleCourseGroup,
  splitUnmatched,
  hasCourseCount,
  isMissingListUnsettled,
  progressLabel,
  remainingCoursesLabel,
  remainingLabel,
  countedCreditsLabel,
  collectRemaining,
  countPending,
  CANDIDATE_PREVIEW_COUNT,
  visibleCandidates,
} from '../src/pages/ResultsPage/results.presentation.ts';
const scenarios = [
  'pending',
  'pending-unmet',
  'unmet',
  'met',
  'review',
  'program-difference',
  'thesis-unmet',
];

test('빈 값과 알 수 없는 프로그램은 공학으로 추정하지 않는다', () => {
  for (const value of ['', '   ', 'unknown', '일반x']) assert.equal(parseProgram(value), null);
});
test('프로그램의 기존 문자열과 API 값을 호환한다', () => {
  for (const value of ['일반', '일반 프로그램', ' GENERAL '])
    assert.equal(parseProgram(value), 'general');
  for (const value of ['공학', '공학 프로그램', ' Engineering '])
    assert.equal(parseProgram(value), 'engineering');
});
test('세부전공을 인식하되 빈 값과 알 수 없는 값은 추정하지 않는다', () => {
  for (const value of ['AI', '인공지능전공', ' ai ']) assert.equal(parseSubMajor(value), 'ai');
  for (const value of ['SW', '소프트웨어전공', 'software'])
    assert.equal(parseSubMajor(value), 'software');
  for (const value of ['', ' ', 'unknown']) assert.equal(parseSubMajor(value), null);
});
test('mock 최상위 필드는 API 응답 계약과 같다', () => {
  assert.deepEqual(Object.keys(getMockResults('met', 'engineering', 'ai')).sort(), [
    'common_requirements',
    'excluded_courses',
    'graduation_status',
    'pending_data',
    'planned_included',
    'program_results',
    'unmatched_courses',
    'warnings',
  ]);
});
test('공학은 공학·일반 순서, 일반은 일반만 반환한다', () => {
  for (const scenario of scenarios) {
    assert.deepEqual(
      getMockResults(scenario, 'engineering', 'ai').program_results.map((r) => r.program),
      ['engineering', 'general'],
    );
    assert.deepEqual(
      getMockResults(scenario, 'general', 'ai').program_results.map((r) => r.program),
      ['general'],
    );
  }
});
test('AI는 지정 5과목 중 3과목이면 충족이며 나머지는 개별 필수과목이 아니다', () => {
  const result = getMockResults('met', 'engineering', 'ai');
  const item = result.common_requirements.find((r) => r.id === 'sub_major_required');
  assert.equal(hasCourseCount(item), true);
  assert.equal(item.required_count, 3);
  assert.equal(item.completed_count, 3);
  assert.equal(item.courses.length, 5);
  assert.equal(item.courses.filter((course) => course.completed).length, 3);
  assert.equal(item.status, 'met');
  assert.equal(
    result.program_results.every((r) => r.missing_required_courses.length === 0),
    true,
  );
});
test('AI 미충족 예시의 이수 개수와 과목 목록이 일치한다', () => {
  const item = getMockResults('unmet', 'general', 'ai').common_requirements.find(
    (r) => r.id === 'sub_major_required',
  );
  assert.equal(item.completed_count, 1);
  assert.equal(item.courses.filter((course) => course.completed).length, item.completed_count);
  assert.equal(item.status, 'unmet');
});
test('SW 응답에는 세부전공필수 항목 자체가 없다', () => {
  for (const scenario of scenarios)
    assert.deepEqual(
      getMockResults(scenario, 'engineering', 'software').common_requirements.map((r) => r.id),
      ['thesis', 'topcit'],
    );
});
test('공통 요건은 한 번만 존재하며 가공한 공학 추가요건은 없다', () => {
  const result = getMockResults('met', 'engineering', 'ai');
  assert.deepEqual(
    result.common_requirements.map((r) => r.id),
    ['sub_major_required', 'thesis', 'topcit'],
  );
  for (const program of result.program_results) {
    assert.equal('specialRequirements' in program, false);
    assert.deepEqual(program.course_groups, []);
  }
});
test('프로그램 비교 예시는 학점만 다르며 일반 선택 시 최종 판정도 충족이다', () => {
  const result = getMockResults('program-difference', 'engineering', 'ai');
  assert.deepEqual(
    result.program_results.map((r) => r.status),
    ['unmet', 'met'],
  );
  assert.deepEqual(
    result.program_results.map((r) => r.categories[0].earned),
    [12, 18],
  );
  assert.equal(
    result.common_requirements.every((r) => r.status === 'met'),
    true,
  );
  assert.equal(result.graduation_status, 'unmet');
  assert.equal(getMockResults('program-difference', 'general', 'ai').graduation_status, 'met');
});
test('논문 미충족은 프로그램 학점이 충족이어도 최종 미충족이다', () => {
  const result = getMockResults('thesis-unmet', 'engineering', 'ai');
  assert.equal(result.graduation_status, 'unmet');
  assert.equal(
    result.program_results.every((r) => r.status === 'met' && r.total.remaining === 0),
    true,
  );
  assert.deepEqual(
    result.common_requirements.filter((r) => r.status !== 'met').map((r) => r.id),
    ['thesis'],
  );
});
test('미매칭 과목은 API 상태에 review를 추가하지 않고 별도 안내한다', () => {
  const result = getMockResults('review', 'engineering', 'ai');
  assert.equal(result.graduation_status, 'met');
  assert.equal(result.unmatched_courses[0].index, 7);
  assert.deepEqual(getResultSummary(result), {
    status: 'review',
    label: '확인 필요',
    needsReview: true,
  });
});
test('화면은 서버의 최종 판정을 재계산해 덮어쓰지 않는다', () => {
  const result = getMockResults('met', 'engineering', 'ai');
  result.graduation_status = 'unmet';
  assert.deepEqual(getResultSummary(result), {
    status: 'unmet',
    label: '졸업요건 미충족',
    needsReview: false,
  });
});
test('모든 fixture 조합의 판정·학점·선택 개수가 일관된다', () => {
  for (const scenario of scenarios)
    for (const program of ['engineering', 'general'])
      for (const subMajor of ['ai', 'software']) {
        const result = getMockResults(scenario, program, subMajor);
        assert.equal(
          result.graduation_status,
          combineStatus(
            [...result.common_requirements, ...result.program_results].map((r) => r.status),
          ),
        );
        const statuses = [
          result.graduation_status,
          ...result.common_requirements.map((r) => r.status),
        ];
        for (const r of result.program_results) {
          statuses.push(r.status, r.total.status, ...r.categories.map((c) => c.status));
          const decided = r.categories.every((c) => c.earned !== null && c.remaining !== null);
          if (decided)
            for (const key of ['required', 'earned', 'remaining'])
              assert.equal(
                r.categories.reduce((sum, c) => sum + c[key], 0),
                r.total[key],
              );
          for (const credit of [r.total, ...r.categories])
            if (credit.earned === null || credit.remaining === null)
              assert.equal(credit.status, 'pending');
            else assert.equal(credit.remaining, Math.max(0, credit.required - credit.earned));
        }
        assert.equal(
          statuses.every((status) => ['met', 'unmet', 'pending'].includes(status)),
          true,
        );
        for (const item of result.common_requirements.filter(hasCourseCount))
          assert.equal(
            item.completed_count,
            item.courses.filter((course) => course.completed).length,
          );
      }
});
test('학점 비율은 0~100으로 제한하고 0분모·비정상 값에 안전하다', () => {
  for (const [required, earned, expected] of [
    [130, 130, 100],
    [130, 140, 100],
    [130, -1, 0],
    [0, 0, 0],
    [130, 65, 50],
    [130, NaN, 0],
  ])
    assert.equal(creditProgress({ required, earned, remaining: 0, status: 'met' }), expected);
});
test('Boolean 요건에는 선택 과목 개수 표시를 만들지 않는다', () => {
  assert.equal(hasCourseCount({ id: 'thesis', label: '논문', status: 'met' }), false);
});
test('각 호출은 독립적인 응답·과목 배열을 반환한다', () => {
  const first = getMockResults('met', 'engineering', 'ai');
  first.common_requirements[0].courses[0].completed = false;
  first.program_results[0].categories[0].earned = 0;
  const next = getMockResults('met', 'engineering', 'ai');
  assert.equal(next.common_requirements[0].courses[0].completed, true);
  assert.equal(next.program_results[0].categories[0].earned, 18);
});
test('판정 보류 예시는 지금 서버처럼 최종 pending과 보류 사유를 낸다', () => {
  const result = getMockResults('pending', 'engineering', 'ai');
  assert.equal(result.graduation_status, 'pending');
  assert.deepEqual(getResultSummary(result), {
    status: 'pending',
    label: '졸업요건 판정 보류',
    needsReview: false,
  });
  for (const program of result.program_results) {
    assert.equal(program.status, 'pending');
    for (const category of program.categories) {
      assert.equal(category.status, 'pending');
      // 서버처럼 required는 숫자, earned·remaining만 null
      assert.equal(typeof category.required, 'number');
      assert.equal(category.earned, null);
      assert.equal(category.remaining, null);
      assert.ok(category.reason);
    }
  }
  assert.ok(result.warnings.length > 0);
  assert.ok(result.pending_data.length > 0);
});
test('최종 판정은 unmet > pending > met 순서로 합친다', () => {
  assert.equal(combineStatus(['met', 'pending', 'unmet']), 'unmet');
  assert.equal(combineStatus(['met', 'pending']), 'pending');
  assert.equal(combineStatus(['met', 'met']), 'met');
});
test('판정할 수 없는 숫자는 —와 보류 문구로 표시한다', () => {
  assert.equal(formatCredit(null), '—');
  assert.equal(formatCredit(0), '0');
  assert.equal(formatCredit(12.5), '12.5');
  assert.equal(
    remainingLabel({ required: null, earned: null, remaining: null, status: 'pending' }),
    '부족 학점 판정 보류',
  );
  assert.equal(
    remainingLabel({ required: 130, earned: 98, remaining: 32, status: 'unmet' }),
    '32학점 부족',
  );
  assert.equal(
    creditProgress({ required: null, earned: 98, remaining: null, status: 'pending' }),
    0,
  );
});
test('제외 과목은 요청 index와 사유를 그대로 전달한다', () => {
  const result = getMockResults('review', 'general', 'software');
  assert.deepEqual(
    result.excluded_courses.map((c) => c.index),
    [3],
  );
  assert.match(result.excluded_courses[0].reason, /F/);
});
test('총학점이 부족하면 영역이 보류여도 프로그램은 unmet이고, 빈 미이수 목록을 확정하지 않는다', () => {
  const result = getMockResults('pending-unmet', 'engineering', 'ai');
  for (const program of result.program_results) {
    assert.equal(program.status, 'unmet');
    assert.equal(program.total.earned, 100);
    assert.equal(program.missing_required_courses.length, 0);
    assert.equal(isMissingListUnsettled(program, result), true);
  }
  assert.equal(result.graduation_status, 'unmet');
});
test('보류 영역도 pending_data도 없을 때만 미이수 목록을 확정으로 본다', () => {
  const met = getMockResults('met', 'general', 'software');
  assert.equal(isMissingListUnsettled(met.program_results[0], met), false);
  const withPendingData = { ...met, pending_data: ['something'] };
  assert.equal(isMissingListUnsettled(met.program_results[0], withPendingData), true);
  const withPendingStatus = { ...met, graduation_status: 'pending' };
  assert.equal(isMissingListUnsettled(met.program_results[0], withPendingStatus), true);
});
test('총학점 요구·이수가 null이면 이수율을 0%가 아니라 —로 표시한다', () => {
  assert.equal(
    progressLabel({ required: null, earned: 98, remaining: null, status: 'pending' }),
    '총학점 이수율 —',
  );
  assert.equal(
    progressLabel({ required: 130, earned: 65, remaining: 65, status: 'unmet' }),
    '총학점 기준 50% 이수',
  );
});

// ── 수강 계획 비교 ────────────────────────────────────
const credit = (required, earned, status) => ({
  required,
  earned,
  remaining: earned === null ? null : Math.max(0, required - earned),
  status,
});
const programResult = (program, status, total, categories, groups = []) => ({
  program,
  status,
  total,
  categories,
  course_groups: groups,
  missing_required_courses: [],
});
const evaluation = (status, programs, common = [], planned = false) => ({
  graduation_status: status,
  common_requirements: common,
  program_results: programs,
  unmatched_courses: [],
  excluded_courses: [],
  pending_data: [],
  warnings: [],
  planned_included: planned,
});
const capstone = (status, done) => ({
  id: 'required_capstone',
  label: '캡스톤 택1',
  status,
  required_count: 1,
  completed_count: done,
  courses: [],
});

test('comparePlan은 총학점·영역의 현재→수강 후 값과 미충족→충족 변화를 표시한다', () => {
  const topcit = [{ id: 'topcit', label: 'TOPCIT 응시', status: 'met' }];
  const current = evaluation(
    'unmet',
    [
      programResult(
        'general',
        'unmet',
        credit(133, 127, 'unmet'),
        [
          { id: 'major', label: '전공', ...credit(60, 54, 'unmet') },
          { id: 'general_education', label: '교양', ...credit(31, 31, 'met') },
          { id: 'pending_area', label: '보류 영역', ...credit(10, null, 'pending') },
        ],
        [capstone('unmet', 0)],
      ),
    ],
    topcit,
  );
  const simulated = evaluation(
    'met',
    [
      programResult(
        'general',
        'met',
        credit(133, 133, 'met'),
        [
          { id: 'major', label: '전공', ...credit(60, 60, 'met') },
          { id: 'general_education', label: '교양', ...credit(31, 31, 'met') },
          { id: 'pending_area', label: '보류 영역', ...credit(10, 10, 'met') },
        ],
        [capstone('met', 1)],
      ),
    ],
    topcit,
    true,
  );
  const comparison = comparePlan(current, simulated);
  assert.equal(comparison.beforeStatus, 'unmet');
  assert.equal(comparison.afterStatus, 'met');
  const [program] = comparison.programs;
  assert.deepEqual([program.beforeStatus, program.afterStatus], ['unmet', 'met']);
  assert.deepEqual(
    program.rows.map((row) => [row.id, row.required, row.before, row.after, row.becameMet]),
    [
      ['total', 133, 127, 133, true],
      ['major', 60, 54, 60, true],
      ['general_education', 31, 31, 31, false],
      // 보류에서 충족은 '미충족 → 충족'이 아니므로 강조하지 않는다.
      ['pending_area', 10, null, 10, false],
    ],
  );
  assert.deepEqual(comparison.newlyMet, ['일반 총학점', '일반 전공', '일반 캡스톤 택1']);
});

test('comparePlan은 현재 결과에 없는 영역을 이전 값 없음으로 둔다', () => {
  const current = evaluation('unmet', [
    programResult('general', 'unmet', credit(133, 100, 'unmet'), []),
  ]);
  const simulated = evaluation('unmet', [
    programResult('general', 'unmet', credit(133, 106, 'unmet'), [
      { id: 'major', label: '전공', ...credit(60, 60, 'met') },
    ]),
  ]);
  const [, major] = comparePlan(current, simulated).programs[0].rows;
  assert.deepEqual([major.before, major.beforeStatus, major.becameMet], [null, null, false]);
});

test('들을 수 있는 과목 개수와 영역 인정 학점 표시', () => {
  const courses = [
    { name: '가', course_numbers: [], credits: 3, counted_credits: 3 },
    { name: '나', course_numbers: [], credits: 3, counted_credits: null },
  ];
  assert.equal(remainingCoursesLabel(courses), '들을 수 있는 과목 2개');
  assert.equal(countedCreditsLabel({ label: '설계' }, courses[0]), '설계 3학점');
  assert.equal(countedCreditsLabel({ label: '설계' }, courses[1]), null);
});
test('mock 응답의 영역은 remaining_courses를 항상 갖고 미충족 영역에만 채운다', () => {
  for (const scenario of scenarios) {
    for (const program of getMockResults(scenario, 'engineering', 'ai').program_results) {
      for (const category of program.categories) {
        assert.ok(Array.isArray(category.remaining_courses));
        if (category.status !== 'unmet') assert.deepEqual(category.remaining_courses, []);
      }
    }
  }
  const unmet = getMockResults('unmet', 'engineering', 'ai').program_results[0].categories[0];
  assert.equal(unmet.status, 'unmet');
  assert.ok(unmet.remaining_courses.length > 0);
});

const notice = (index, reason = '과목 데이터에서 찾지 못했습니다.') => ({
  index,
  name: '과목' + index,
  reason,
});
test('매칭 실패 과목을 교양(교필·교선)과 그 외로 나눈다', () => {
  const courses = [
    { category: '교필' },
    { category: ' 교선 ' },
    { category: '전선' },
    { category: '' },
  ];
  const result = { unmatched_courses: [notice(0), notice(1), notice(2), notice(3), notice(9)] };
  const { liberal, other } = splitUnmatched(result, courses);
  assert.deepEqual(
    liberal.map((n) => n.index),
    [0, 1],
  );
  // 전공·빈 이수구분·범위 밖 index는 모두 other로 본다
  assert.deepEqual(
    other.map((n) => n.index),
    [2, 3, 9],
  );
});
test('교양 과목이어도 모호 매칭 안내는 other로 본다', () => {
  const ambiguous = notice(
    0,
    '같은 이름·학수번호의 과목 후보가 여러 개라 하나로 확정하지 못했습니다.',
  );
  const { liberal, other } = splitUnmatched({ unmatched_courses: [ambiguous] }, [
    { category: '교필' },
  ]);
  assert.equal(liberal.length, 0);
  assert.equal(other.length, 1);
});
test('교양 과목만 매칭 실패면 헤드라인은 서버 판정을 보여 준다', () => {
  const result = getMockResults('thesis-unmet', 'engineering', 'ai');
  result.unmatched_courses = [notice(0), notice(1)];
  const courses = [{ category: '교필' }, { category: '교선' }];
  assert.deepEqual(getResultSummary(result, courses), {
    status: 'unmet',
    label: '졸업요건 미충족',
    needsReview: false,
  });
  // 전공 등 교양 외 과목이 하나라도 있으면 확인 필요
  const mixed = [{ category: '교필' }, { category: '전선' }];
  assert.equal(getResultSummary(result, mixed).label, '확인 필요');
});
test('과목 1개·필요 1과목 그룹만 한 줄 표시 대상이다', () => {
  const course = { course_code: null, name: 'C프로그래밍', completed: false };
  const group = { id: 'g', label: '필수 이수: C프로그래밍', status: 'unmet', completed_count: 0 };
  assert.equal(isSingleCourseGroup({ ...group, required_count: 1, courses: [course] }), true);
  assert.equal(
    isSingleCourseGroup({ ...group, required_count: 1, courses: [course, course] }),
    false,
  );
  assert.equal(isSingleCourseGroup({ ...group, required_count: 2, courses: [course] }), false);
});

// ── 남은 요건 ─────────────────────────────────────────
test('collectRemaining은 공통·총학점·영역·과목 요건의 미충족만 부족량과 함께 모은다', () => {
  const remaining = [
    { name: '자료구조', course_numbers: ['1234'], credits: 3, counted_credits: null },
  ];
  const result = evaluation(
    'unmet',
    [
      programResult(
        'engineering',
        'unmet',
        credit(133, 127, 'unmet'),
        [
          {
            id: 'engineering_subject',
            label: '공학주제',
            ...credit(60, 57, 'unmet'),
            remaining_courses: remaining,
          },
          { id: 'msc', label: '수리와자연', ...credit(30, 30, 'met'), remaining_courses: [] },
          { id: 'p', label: '보류', ...credit(10, null, 'pending'), remaining_courses: [] },
        ],
        [capstone('unmet', 0)],
      ),
      programResult('general', 'met', credit(133, 133, 'met'), []),
    ],
    [
      { id: 'thesis', label: "졸업논문(작품) '가' 판정", status: 'unmet' },
      { id: 'topcit', label: 'TOPCIT 응시', status: 'met' },
      {
        ...capstone('unmet', 1),
        id: 'sub_major_required',
        label: '세부전공필수',
        required_count: 3,
      },
    ],
  );
  const items = collectRemaining(result);
  assert.deepEqual(
    items.map((item) => [item.scope, item.label, item.shortage]),
    [
      ['공통', "졸업논문(작품) '가' 판정", '아직 충족하지 않음'],
      ['공통', '세부전공필수', '2과목 부족'],
      ['공학', '총학점', '6학점 부족'],
      ['공학', '공학주제', '3학점 부족'],
      ['공학', '캡스톤 택1', '1과목 부족'],
    ],
  );
  assert.deepEqual(items[3].candidates, [
    { ...remaining[0], detail: null, classification: '전선' },
  ]);
  assert.deepEqual(items[2].candidates, []);
  assert.equal(countPending(result), 1);
});
test('공학·일반 총학점 부족량이 같으면 카드 하나로, 다르면 따로 보여 준다', () => {
  const same = evaluation('unmet', [
    programResult('engineering', 'unmet', credit(133, 130, 'unmet'), []),
    programResult('general', 'unmet', credit(133, 130, 'unmet'), []),
  ]);
  assert.deepEqual(
    collectRemaining(same).map((item) => [item.scope, item.label, item.shortage]),
    [['공학·일반', '총학점', '3학점 부족']],
  );
  const differ = evaluation('unmet', [
    programResult('engineering', 'unmet', credit(133, 130, 'unmet'), []),
    programResult('general', 'unmet', credit(120, 110, 'unmet'), []),
  ]);
  assert.deepEqual(
    collectRemaining(differ).map((item) => [item.scope, item.shortage]),
    [
      ['공학', '3학점 부족'],
      ['일반', '10학점 부족'],
    ],
  );
});
test('과목 요건 카드는 아직 이수하지 않은 지정 과목을 응답에 있는 학점·이수구분으로 보여 준다', () => {
  const group = {
    id: 'required_capstone',
    label: '산학협력캡스톤설계1·2 중 1과목',
    status: 'unmet',
    required_count: 1,
    completed_count: 0,
    courses: [
      { course_code: null, name: '산학협력캡스톤설계1', completed: false },
      { course_code: '7777', name: '산학협력캡스톤설계2', completed: false },
      { course_code: null, name: '이미 들은 과목', completed: true },
      { course_code: null, name: '정보 없는 과목', completed: false },
    ],
  };
  const design = {
    id: 'engineering_design',
    label: '설계',
    ...credit(12, 6, 'unmet'),
    remaining_courses: [
      { name: '산학협력캡스톤설계1', course_numbers: ['1111'], credits: 3, counted_credits: 3 },
    ],
  };
  const engineering = programResult(
    'engineering',
    'unmet',
    credit(133, 133, 'met'),
    [design],
    [group],
  );
  engineering.missing_required_courses = [
    { course_code: '0000-0-7777-00', name: '산학협력캡스톤설계2', credits: 3, category: '전선' },
  ];
  const result = evaluation('unmet', [engineering]);
  const card = collectRemaining(result).find((item) => item.label === group.label);
  assert.deepEqual(
    card.candidates.map((c) => [c.name, c.credits, c.classification, c.course_numbers]),
    [
      ['산학협력캡스톤설계1', 3, '전선', ['1111']],
      ['산학협력캡스톤설계2', 3, '전선', ['7777']],
      ['정보 없는 과목', null, null, []],
    ],
  );
  assert.equal(card.candidates[0].detail, '설계 3학점');
});
test('모두 충족이면 남은 요건이 없다', () => {
  const result = evaluation('met', [programResult('general', 'met', credit(133, 140, 'met'), [])]);
  assert.deepEqual(collectRemaining(result), []);
  assert.equal(countPending(result), 0);
});
test('추천 과목은 처음 6개만 보이고 펼치면 전부 보인다', () => {
  const list = Array.from({ length: 9 }, (_, i) => i);
  assert.equal(CANDIDATE_PREVIEW_COUNT, 6);
  assert.deepEqual(visibleCandidates(list, false), [0, 1, 2, 3, 4, 5]);
  assert.equal(visibleCandidates(list, true).length, 9);
  assert.deepEqual(visibleCandidates([1, 2], false), [1, 2]);
});
