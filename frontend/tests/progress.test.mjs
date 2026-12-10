import test from 'node:test';
import assert from 'node:assert/strict';
import { getMockResults } from '../src/pages/ResultsPage/results.mock.ts';
import {
  countSemesters,
  getHeroHeadline,
  neededLabel,
  signedCredits,
  summarizeProgress,
} from '../src/pages/ResultsPage/results.progress.ts';

const row = (year, term, grade) => ({ year, term, grade, category: '전선' });

/** n개 정규 학기(2020 1학기부터)에 성적이 있는 과목 목록 */
function semesters(n) {
  const rows = [];
  for (let i = 0; i < n; i++) rows.push(row(2020 + Math.floor(i / 2), String((i % 2) + 1), 'A0'));
  return rows;
}

/** 총학점만 지정한 미충족 결과. 교양 외 매칭 실패 과목은 없다 */
function resultWith(shortages, status = 'unmet') {
  const result = getMockResults('unmet', 'engineering', 'ai');
  result.graduation_status = status;
  result.unmatched_courses = [];
  result.program_results = result.program_results.map((program, index) => {
    const remaining = shortages[index] ?? 0;
    return {
      ...program,
      total: {
        ...program.total,
        required: 133,
        earned: 133 - remaining,
        remaining,
        status: remaining > 0 ? 'unmet' : 'met',
      },
    };
  });
  return result;
}

test('수강 중·예정 학기 수는 성적이 모두 빈 정규 학기만 센다', () => {
  const rows = [
    row(2024, '1', 'A'),
    row(2024, '2', null),
    row(2025, '1', null),
    row(2025, 'summer', null),
  ];
  assert.equal(countSemesters(rows).plannedSemesters, 2);
});
test('성적이 있는 정규 학기만 이수 학기로 센다', () => {
  const rows = [row(2024, '1', 'A+'), row(2024, '1', 'B0'), row(2024, '2', 'C+')];
  assert.deepEqual(countSemesters(rows), { completedSemesters: 2, plannedSemesters: 0 });
});
test('성적이 모두 빈 정규 학기는 수강 중이고 이수 학기에 넣지 않는다', () => {
  const rows = [row(2024, '1', 'A+'), row(2024, '2', null), row(2024, '2', '  ')];
  assert.deepEqual(countSemesters(rows), { completedSemesters: 1, plannedSemesters: 1 });
});
test('성적 없는 행이 섞여도 성적 있는 학기는 수강 중이 아니다', () => {
  const rows = [row(2024, '1', 'A+'), row(2024, '1', null)];
  assert.deepEqual(countSemesters(rows), { completedSemesters: 1, plannedSemesters: 0 });
});
test('여름·겨울학기는 학기 수에 넣지 않는다', () => {
  const rows = [row(2024, '1', 'A+'), row(2024, 'summer', 'A0'), row(2024, 'winter', null)];
  assert.deepEqual(countSemesters(rows), { completedSemesters: 1, plannedSemesters: 0 });
});
test('(삭제) 성적도 그 학기를 다닌 것으로 본다', () => {
  assert.equal(countSemesters([row(2023, '2', 'C+(삭제)')]).completedSemesters, 1);
});
test('같은 학기 번호라도 연도가 다르면 다른 학기다', () => {
  assert.equal(countSemesters([row(2023, '1', 'A'), row(2024, '1', 'A')]).completedSemesters, 2);
});

test('평균 속도와 학기당 필요 학점을 계산한다', () => {
  const summary = summarizeProgress(resultWith([28, 28]), semesters(6));
  assert.equal(summary.completedSemesters, 6);
  assert.equal(summary.remainingSemesters, 2);
  assert.equal(summary.averagePaceCredits, 100); // 133 / 8 * 6 = 99.75
  assert.equal(summary.earnedTotal, 105);
  assert.equal(summary.neededPerSemester, 14);
  assert.equal(summary.exceedsMax, false);
  assert.equal(neededLabel(summary), '학기당 14학점 필요 (학기당 최대 19학점)');
});
test('공학은 두 프로그램 중 부족분이 큰 쪽으로 계산한다', () => {
  const summary = summarizeProgress(resultWith([10, 30]), semesters(6));
  assert.equal(summary.shortage, 30);
  assert.equal(summary.earnedTotal, 103);
  assert.equal(summary.neededPerSemester, 15);
});
test('학기당 필요 학점이 19를 넘으면 사실을 풀어 쓴다', () => {
  const summary = summarizeProgress(resultWith([45]), semesters(6));
  assert.equal(summary.neededPerSemester, 23);
  assert.equal(summary.exceedsMax, true);
  assert.equal(summary.maxCoverable, 38);
  const label = neededLabel(summary);
  assert.match(label, /학기당 23학점 필요/);
  assert.match(label, /38학점/);
  assert.match(label, /계절학기/);
});
test('부족 학점이 없으면 학기당 필요 학점을 계산하지 않는다', () => {
  const summary = summarizeProgress(resultWith([0, 0]), semesters(6));
  assert.equal(summary.neededPerSemester, null);
  assert.equal(neededLabel(summary), '부족 학점 없음');
});
test('이수 학기가 0이거나 총학점을 모르면 진행도를 만들지 않는다', () => {
  assert.equal(summarizeProgress(resultWith([28]), []), null);
  assert.equal(summarizeProgress(resultWith([28]), [row(2024, '1', null)]), null);
  const unknown = resultWith([28]);
  unknown.program_results = unknown.program_results.map((program) => ({
    ...program,
    total: { ...program.total, remaining: null },
  }));
  assert.equal(summarizeProgress(unknown, semesters(3)), null);
});
test('8학기 이상이면 남은 학기가 0이고 필요 학점은 없다', () => {
  const summary = summarizeProgress(resultWith([10]), semesters(9));
  assert.equal(summary.remainingSemesters, 0);
  assert.equal(summary.neededPerSemester, null);
  assert.equal(neededLabel(summary), '남은 정규 학기 없음');
});
test('평균 속도 차이는 부호를 붙여 보여 준다', () => {
  assert.deepEqual([signedCredits(5), signedCredits(-3), signedCredits(0)], ['+5', '-3', '0']);
});

test('8학기 전 미충족은 중립 진행도 제목으로 바꾼다', () => {
  const result = resultWith([28, 28]);
  const headline = getHeroHeadline(result, semesters(6));
  assert.equal(headline.progress, true);
  assert.match(headline.label, /^졸업까지 28학점 · 요건 \d+개 남음$/);
  assert.equal(headline.caption, '6학기 이수 · 재학 중 기준');
  assert.equal(headline.label.includes('미충족'), false);
});
test('8학기 이상이면 기존 제목을 그대로 쓴다', () => {
  const headline = getHeroHeadline(resultWith([28]), semesters(8));
  assert.deepEqual(headline, { label: '졸업요건 미충족', caption: null, progress: false });
});
test('과목 목록이 없거나 이수 학기가 0이면 기존 제목을 그대로 쓴다', () => {
  for (const courses of [[], [row(2024, '1', null)]])
    assert.deepEqual(getHeroHeadline(resultWith([28]), courses), {
      label: '졸업요건 미충족',
      caption: null,
      progress: false,
    });
});
test('충족·보류는 기존 제목을 그대로 쓴다', () => {
  assert.equal(getHeroHeadline(resultWith([0], 'met'), semesters(4)).label, '졸업요건 충족');
  assert.equal(getHeroHeadline(resultWith([28], 'pending'), semesters(4)).progress, false);
});
test('확인 필요 상태는 진행도 제목으로 바꾸지 않는다', () => {
  const result = resultWith([28]);
  result.unmatched_courses = [{ index: 0, name: '미상', reason: '과목 데이터에 없음' }];
  const courses = semesters(4).map((course) => ({ ...course, category: '전선' }));
  const headline = getHeroHeadline(result, courses);
  assert.equal(headline.label, '확인 필요');
  assert.equal(headline.progress, false);
});
