// 현재 판정과 수강 예정 과목 시뮬레이션 판정을 나란히 보여 주기 위한 순수 함수. 값은 서버 응답 그대로 쓴다.
import type {
  CommonRequirement,
  CreditRequirement,
  EvaluationResult,
  Program,
  ResultStatus,
} from './result.types';

export interface ComparisonRow {
  id: string;
  label: string;
  required: number | null;
  before: number | null;
  after: number | null;
  beforeStatus: ResultStatus | null;
  afterStatus: ResultStatus;
  /** 현재 미충족에서 수강 후 충족으로 바뀌었는지 */
  becameMet: boolean;
}

export interface ProgramComparison {
  program: Program;
  beforeStatus: ResultStatus | null;
  afterStatus: ResultStatus;
  /** 첫 행은 총학점, 이후는 영역(categories) 순서 */
  rows: ComparisonRow[];
}

export interface PlanComparison {
  beforeStatus: ResultStatus;
  afterStatus: ResultStatus;
  programs: ProgramComparison[];
  /** 수강 계획으로 충족으로 바뀐 요건 이름(총학점·영역·과목 요건·공통 요건) */
  newlyMet: string[];
}

function becameMet(before: ResultStatus | null | undefined, after: ResultStatus): boolean {
  return before === 'unmet' && after === 'met';
}

function row(
  id: string,
  label: string,
  current: CreditRequirement | undefined,
  simulated: CreditRequirement,
): ComparisonRow {
  return {
    id,
    label,
    required: simulated.required,
    before: current?.earned ?? null,
    after: simulated.earned,
    beforeStatus: current?.status ?? null,
    afterStatus: simulated.status,
    becameMet: becameMet(current?.status, simulated.status),
  };
}

function statusById<T extends { id: string; status: ResultStatus }>(items: readonly T[]) {
  return new Map(items.map((item) => [item.id, item.status]));
}

const programLabels: Record<Program, string> = { engineering: '공학', general: '일반' };

/** 시뮬레이션 결과 기준으로 현재 결과와 비교한다. 현재 결과에 없는 항목은 이전 값을 null로 둔다 */
export function comparePlan(
  current: EvaluationResult,
  simulated: EvaluationResult,
): PlanComparison {
  const newlyMet: string[] = [];
  const programs = simulated.program_results.map((after) => {
    const before = current.program_results.find((item) => item.program === after.program);
    const prefix = programLabels[after.program];
    const rows = [
      row('total', '총학점', before?.total, after.total),
      ...after.categories.map((category) =>
        row(
          category.id,
          category.label,
          before?.categories.find((item) => item.id === category.id),
          category,
        ),
      ),
    ];
    for (const item of rows) {
      if (item.becameMet) newlyMet.push(`${prefix} ${item.label}`);
    }
    const groups = statusById(before?.course_groups ?? []);
    for (const group of after.course_groups) {
      if (becameMet(groups.get(group.id), group.status)) newlyMet.push(`${prefix} ${group.label}`);
    }
    return {
      program: after.program,
      beforeStatus: before?.status ?? null,
      afterStatus: after.status,
      rows,
    };
  });
  const common = statusById<CommonRequirement>(current.common_requirements);
  for (const item of simulated.common_requirements) {
    if (becameMet(common.get(item.id), item.status)) newlyMet.push(item.label);
  }
  return {
    beforeStatus: current.graduation_status,
    afterStatus: simulated.graduation_status,
    programs,
    newlyMet,
  };
}
