// 업로드 전에 브라우저에서 하는 가벼운 파일 확인. 실제 형식 판별은 서버가 파일 내용으로 한다.

export type TranscriptFileKind = 'mhtml' | 'pdf';

export const MAX_TRANSCRIPT_BYTES = 10 * 1024 * 1024;

/** input의 accept 속성. mhtml의 MIME 타입은 OS·브라우저마다 달라 확장자를 함께 둔다. */
export const TRANSCRIPT_ACCEPT = '.mhtml,.mht,multipart/related,.pdf,application/pdf';

const MHTML_EXTENSIONS = ['.mhtml', '.mht'];

/** 확장자(와 PDF는 MIME 타입)로 형식을 고른다. 지원하지 않으면 null */
export function transcriptFileKind(name: string, type: string): TranscriptFileKind | null {
  const lower = name.toLowerCase();
  // mhtml의 MIME 타입은 빈 값·multipart/related·message/rfc822 등으로 제각각이라 확장자만 본다.
  if (MHTML_EXTENSIONS.some((extension) => lower.endsWith(extension))) return 'mhtml';
  if (lower.endsWith('.pdf') && (!type || type === 'application/pdf')) return 'pdf';
  return null;
}

export type TranscriptFileCheck =
  { ok: true; kind: TranscriptFileKind } | { ok: false; message: string };

export function checkTranscriptFile(file: {
  name: string;
  type: string;
  size: number;
}): TranscriptFileCheck {
  const kind = transcriptFileKind(file.name, file.type);
  if (!kind) {
    return {
      ok: false,
      message:
        'KLAS 성적조회 페이지를 저장한 .mhtml 파일 또는 이수내역 .pdf 파일만 선택할 수 있습니다.',
    };
  }
  if (file.size === 0 || file.size > MAX_TRANSCRIPT_BYTES) {
    return { ok: false, message: '파일 크기는 0바이트보다 크고 10 MiB 이하여야 합니다.' };
  }
  return { ok: true, kind };
}
