/**
 * 결과 화면 진행도(참고값)에 쓰는 학기·학점 기준. 졸업 판정에는 쓰지 않는다.
 * 출처: 광운대학교 2026학년도 2학기 수강신청 자료집, "나. 학기당 수강신청 학점 범위" 및
 * "다. 조건부 최대학점 추가 신청제도" (프로젝트 소유자 확인 2026-12-11, docs/data-verification.md 참고).
 */

/** 정규 학기 수(여름·겨울 계절학기는 학기로 세지 않는다) */
export const STANDARD_SEMESTERS = 8;
/** 2017학번 이후 학기당 최소 신청 학점 */
export const MIN_CREDITS_PER_SEMESTER = 12;
/** 2017학번 이후 학기당 최대 신청 학점(기본값) */
export const MAX_CREDITS_PER_SEMESTER = 19;
/** 졸업예정학기(8학기째)의 최소 신청 학점 */
export const MIN_CREDITS_GRADUATING_SEMESTER = 6;
/** 직전 학기 평점이 이 값 이상이면 최대 학점을 더 신청할 수 있다 */
export const BONUS_GPA_THRESHOLD = 3.5;
/** 위 조건을 만족할 때 추가로 신청할 수 있는 학점 */
export const BONUS_CREDITS = 3;
