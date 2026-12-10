// ApiError를 화면에 보여 줄 문장으로 바꾼다. code별 안내는 docs/api-spec.md의 에러 표를 따른다.
import { ApiError, VALIDATION_ERROR } from './errors.ts';

export type ApiAction = 'parse' | 'evaluate';

/** 업로드한 파일 형식. parse 오류 안내를 형식에 맞게 고를 때 쓴다. */
export type UploadKind = 'pdf' | 'mhtml';

export interface ErrorView {
  /** 화면에 보여 줄 주 문장 */
  message: string;
  /** 다음에 할 일 안내. 없으면 null */
  guide: string | null;
  /** 같은 입력으로 다시 시도하면 나아질 수 있는지 */
  retryable: boolean;
}

interface CodeMessage {
  message: string;
  guide?: string;
}

const PARSE_MESSAGES: Record<string, CodeMessage> = {
  NOT_PDF: {
    message: 'PDF가 아니거나 손상·암호 설정 등으로 열 수 없는 파일입니다.',
    guide: 'KLAS에서 내려받은 이수내역 원본 PDF인지 확인해 주세요.',
  },
  NO_TEXT_LAYER: {
    message:
      'PDF에서 글자를 읽을 수 없습니다. 인쇄 기능으로 저장했거나 이미지로 된 PDF일 수 있습니다.',
    guide:
      'KLAS 이수내역 화면에서 원본 PDF를 다시 내려받아 주세요. 글자를 선택·복사할 수 있는 파일이어야 하며, 이미지 인식(OCR)은 지원하지 않습니다.',
  },
  TABLE_NOT_FOUND: {
    message: 'PDF에서 이수과목 표를 찾지 못했습니다. KLAS 이수내역 PDF가 맞는지 확인해 주세요.',
    guide:
      '공학인증점검표 등 다른 문서는 지원하지 않습니다. 이수내역 외의 페이지가 함께 들어 있어도 인식하지 못할 수 있습니다.',
  },
  FILE_TOO_LARGE: {
    message: '파일이 너무 큽니다. 10 MiB 이하의 PDF를 선택해 주세요.',
  },
  [VALIDATION_ERROR]: {
    message: '업로드 요청 형식이 올바르지 않습니다. PDF 파일 1개를 다시 선택해 주세요.',
  },
};

// mhtml로 올렸을 때 PARSE_MESSAGES 대신 쓰는 안내. 없는 code는 PARSE_MESSAGES를 따른다.
const MHTML_SAVE_GUIDE =
  'KLAS 성적조회 페이지를 Chrome·Edge에서 열고 [다른 이름으로 저장] → 파일 형식 "웹페이지, 단일 파일(*.mhtml)"로 다시 저장해 주세요.';

const MHTML_PARSE_MESSAGES: Record<string, CodeMessage> = {
  NOT_PDF: {
    message: 'mhtml(웹페이지, 단일 파일) 형식으로 읽을 수 없는 파일입니다.',
    guide: `${MHTML_SAVE_GUIDE} "웹페이지, HTML만"이나 "전체"로 저장한 파일, Safari·Firefox 저장본은 지원하지 않습니다.`,
  },
  TABLE_NOT_FOUND: {
    message:
      'mhtml에서 성적조회 학기 표를 찾지 못했습니다. KLAS 성적조회 페이지를 저장한 파일인지 확인해 주세요.',
    guide: `학기별 성적 표가 화면에 모두 펼쳐진 상태에서 저장해야 합니다. ${MHTML_SAVE_GUIDE}`,
  },
  FILE_TOO_LARGE: {
    message: '파일이 너무 큽니다. 10 MiB 이하의 mhtml을 선택해 주세요.',
  },
  [VALIDATION_ERROR]: {
    message: '업로드 요청 형식이 올바르지 않습니다. mhtml 파일 1개를 다시 선택해 주세요.',
  },
};

const EVALUATE_MESSAGES: Record<string, CodeMessage> = {
  UNSUPPORTED_ADMISSION_YEAR: {
    message: '선택한 입학년도의 졸업요건은 아직 지원하지 않습니다.',
    guide: '현재는 2024학번 졸업요건만 판정할 수 있습니다. 입학년도를 확인해 주세요.',
  },
  UNSUPPORTED_SCOPE: {
    message: '선택한 프로그램·세부전공의 졸업요건 데이터가 아직 없습니다.',
    guide: '프로그램과 세부전공 선택이 맞는지 확인해 주세요.',
  },
  INVALID_RULE_DATA: {
    message: '졸업요건 데이터에 문제가 있어 판정하지 못했습니다.',
    guide: '입력값 문제는 아닙니다. 잠시 후 다시 시도하거나 운영팀에 알려 주세요.',
  },
};

const UNKNOWN_MESSAGE = '알 수 없는 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.';

export function describeApiError(
  error: unknown,
  action: ApiAction,
  uploadKind: UploadKind = 'pdf',
): ErrorView {
  if (!(error instanceof ApiError)) {
    return { message: UNKNOWN_MESSAGE, guide: null, retryable: true };
  }
  const tables =
    action === 'evaluate'
      ? [EVALUATE_MESSAGES]
      : uploadKind === 'mhtml'
        ? [MHTML_PARSE_MESSAGES, PARSE_MESSAGES]
        : [PARSE_MESSAGES];
  const table = tables.find((candidate) => Object.hasOwn(candidate, error.code));
  const known = table?.[error.code];
  if (known) {
    return { message: known.message, guide: known.guide ?? null, retryable: error.retryable };
  }
  // 422(evaluate)는 첫 검증 오류를 담은 error.message를, 그 밖의 코드 없는 응답·네트워크 오류는
  // errors.ts의 기본 문장(또는 서버가 보낸 message)을 그대로 쓴다.
  return { message: error.message || UNKNOWN_MESSAGE, guide: null, retryable: error.retryable };
}
