이 폴더는 데모와 수동 테스트용 **가상** KLAS 성적조회 mhtml 샘플만 둔다. 실제 학생의 이수내역이 아니다.

# 가상 성적조회 샘플

- 이름·학번(홍길동 `2024000001` 등)·성적은 모두 지어낸 값이다. 실제 개인 자료를 고쳐 만들지 않았다.
- 과목명·4자리 과목번호·학점은 2024학번 시드 데이터에서 가져왔다. 교양선택(교선) 과목과 광운인되기의 과목번호, 학정번호의 개설학과 표기는 예시용 가상 값이다.
- 표 구조(학기 표 제목, 9개 열 머리글, 학정번호 표와 축약 표 반복, Chrome의 quoted-printable 단일 파일 형식)만 실제 페이지와 같다.
- 파일은 `backend/scripts/make_sample_mhtml.py`가 만든다. 직접 고치지 말고 스크립트를 고친 뒤 `backend`에서 `python -m scripts.make_sample_mhtml`로 다시 만든다. `backend/tests/test_sample_transcripts.py`가 생성 결과와 같은지, 아래 판정 결과가 나오는지 확인한다.

| 파일 | 학생(가상) | 판정 입력 | 기대 결과 |
| --- | --- | --- | --- |
| `sample_met_engineering_software.mhtml` | 4학년, 공학·소프트웨어 | 논문·TOPCIT 충족 | 전체 충족(총 134, 설계 12, 일반 전공 60) |
| `sample_design_short.mhtml` | 4학년, 공학·소프트웨어 | 논문·TOPCIT 충족 | 설계 9/12, 총 130/133으로 미충족 |
| `sample_general_major_short.mhtml` | 4학년, 공학·소프트웨어 | 논문·TOPCIT 충족 | 공학은 충족, 일반 전공 57/60으로 전체 미충족 |
| `sample_in_progress_ai.mhtml` | 3학년 2학기 재학, 공학·인공지능 | 논문·TOPCIT 미충족 | 세부전공필수 2/3, 2026-2 수강 중 과목(성적 빈 칸)은 수강계획 시뮬레이션용. 재수강 `(삭제)`·`삭제예정` 예시 포함 |
