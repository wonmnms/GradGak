/* global Blob */
import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError } from '../src/api/errors.ts';
import { describeApiError } from '../src/api/errorMessages.ts';
import { createMockClient, MOCK_COURSES } from '../src/api/mock.ts';
import {
  checkTranscriptFile,
  MAX_TRANSCRIPT_BYTES,
  TRANSCRIPT_ACCEPT,
  transcriptFileKind,
} from '../src/pages/UploadPage/transcriptFile.ts';

const MHTML_HEAD =
  'From: <Saved by Blink>\r\nMIME-Version: 1.0\r\nContent-Type: multipart/related;\r\n\ttype="text/html";\r\n\tboundary="b"\r\n\r\n--b\r\n';

const parseError = (code) => new ApiError({ kind: 'http', status: 400, code, message: 'server' });

test('mhtml은 MIME 타입과 관계없이 확장자로, PDF는 확장자와 MIME 타입으로 고른다', () => {
  for (const type of ['', 'multipart/related', 'message/rfc822', 'application/x-mimearchive']) {
    assert.equal(transcriptFileKind('성적조회.mhtml', type), 'mhtml');
  }
  assert.equal(transcriptFileKind('KLAS.MHT', ''), 'mhtml');
  assert.equal(transcriptFileKind('klas.pdf', 'application/pdf'), 'pdf');
  assert.equal(transcriptFileKind('klas.PDF', ''), 'pdf');
  assert.equal(transcriptFileKind('klas.pdf', 'text/html'), null);
  for (const name of ['klas.html', 'klas.webarchive', 'klas.mhtml.txt', 'mhtml']) {
    assert.equal(transcriptFileKind(name, ''), null);
  }
  assert.match(TRANSCRIPT_ACCEPT, /\.mhtml/);
  assert.match(TRANSCRIPT_ACCEPT, /\.pdf/);
});

test('파일 확인은 형식과 크기(0 초과 10 MiB 이하)를 본다', () => {
  assert.deepEqual(checkTranscriptFile({ name: 'a.mhtml', type: '', size: 10 }), {
    ok: true,
    kind: 'mhtml',
  });
  assert.deepEqual(
    checkTranscriptFile({ name: 'a.pdf', type: 'application/pdf', size: MAX_TRANSCRIPT_BYTES }),
    { ok: true, kind: 'pdf' },
  );
  const wrong = checkTranscriptFile({ name: 'a.html', type: 'text/html', size: 10 });
  assert.equal(wrong.ok, false);
  assert.match(wrong.message, /\.mhtml/);
  for (const size of [0, MAX_TRANSCRIPT_BYTES + 1]) {
    const result = checkTranscriptFile({ name: 'a.mhtml', type: '', size });
    assert.equal(result.ok, false);
    assert.match(result.message, /10 MiB/);
  }
});

test('mhtml 업로드 오류는 mhtml 저장 방법을 안내한다', () => {
  for (const code of ['NOT_PDF', 'TABLE_NOT_FOUND']) {
    const view = describeApiError(parseError(code), 'parse', 'mhtml');
    assert.match(view.message, /mhtml/);
    assert.match(view.guide, /웹페이지, 단일 파일/);
  }
  assert.match(describeApiError(parseError('FILE_TOO_LARGE'), 'parse', 'mhtml').message, /mhtml/);
  // mhtml 전용 문장이 없는 코드는 기존 PDF 안내를 그대로 쓴다.
  assert.equal(
    describeApiError(parseError('NO_TEXT_LAYER'), 'parse', 'mhtml').message,
    describeApiError(parseError('NO_TEXT_LAYER'), 'parse').message,
  );
  // 형식을 넘기지 않으면 기존 PDF 안내다.
  assert.match(describeApiError(parseError('TABLE_NOT_FOUND'), 'parse').message, /PDF/);
});

test('mock 클라이언트는 mhtml도 받고, MIME 머리글이 없으면 NOT_PDF를 낸다', async () => {
  const client = createMockClient();
  const parsed = await client.parseTranscript(new Blob([MHTML_HEAD, '<html></html>']));
  assert.equal(parsed.courses.length, MOCK_COURSES.length);
  await assert.rejects(
    client.parseTranscript(new Blob(['<html><body>saved as html only</body></html>'])),
    (error) => error.code === 'NOT_PDF',
  );
  await assert.rejects(
    client.parseTranscript(new Blob(['MIME-Version: 1.0\r\nContent-Type: text/plain\r\n\r\nx'])),
    (error) => error.code === 'NOT_PDF',
  );
});
