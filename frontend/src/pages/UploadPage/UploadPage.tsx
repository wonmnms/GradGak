import { useEffect, useRef, useState } from 'react';
import type { ChangeEvent, FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import Button from '../../components/Button/Button';
import { useDraft } from '../../context/useDraft';
import { api, ApiError, apiConfig, describeApiError } from '../../api';
import type { ErrorView } from '../../api';
import styles from './UploadPage.module.css';
import { checkTranscriptFile, TRANSCRIPT_ACCEPT, transcriptFileKind } from './transcriptFile';

const localError = (message: string): ErrorView => ({ message, guide: null, retryable: false });

export default function UploadPage() {
  const navigate = useNavigate();
  const { loadTranscript } = useDraft();
  const fileRef = useRef<HTMLInputElement>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ErrorView | null>(null);

  // 화면을 떠나면 진행 중인 업로드를 취소한다.
  useEffect(() => () => controllerRef.current?.abort(), []);

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] ?? null;
    setError(null);
    setFile(null);
    if (!selected) return;
    const checked = checkTranscriptFile(selected);
    if (!checked.ok) {
      setError(localError(checked.message));
      event.target.value = '';
      return;
    }
    setFile(selected);
  }

  const kind = file ? transcriptFileKind(file.name, file.type) : null;

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || busy) return;
    const controller = new AbortController();
    controllerRef.current = controller;
    setBusy(true);
    setError(null);
    try {
      const parsed = await api.parseTranscript(file, { signal: controller.signal });
      loadTranscript(parsed);
      navigate('/review');
    } catch (caught) {
      if (caught instanceof ApiError && caught.kind === 'aborted') return;
      setError(describeApiError(caught, 'parse', kind ?? 'pdf'));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.intro}>
        <p className={styles.eyebrow}>STEP 01 / 이수내역 등록</p>
        <h1>KLAS 이수내역 업로드</h1>
        <p className={styles.muted}>
          KLAS 성적조회 페이지를 저장한 파일(.mhtml)을 업로드하면 과목을 추출하고, 다음 단계에서
          직접 확인할 수 있습니다. 이수내역 PDF도 받습니다.
        </p>
      </div>
      <form onSubmit={onSubmit}>
        <section className={styles.card} aria-labelledby="upload-title">
          <div className={styles.cardHeading}>
            <div>
              <h2 id="upload-title">성적조회 파일 선택</h2>
              <p className={styles.muted}>
                성적조회 mhtml(권장) 또는 이수내역 PDF 파일 1개를 준비해 주세요.
              </p>
            </div>
            <span className={styles.badge}>mhtml · PDF · 최대 10 MiB</span>
          </div>
          <input
            ref={fileRef}
            className={styles.hiddenFile}
            id="transcript-file"
            type="file"
            accept={TRANSCRIPT_ACCEPT}
            onChange={onFileChange}
            disabled={busy}
            aria-describedby="file-help"
          />
          <label htmlFor="transcript-file" className={styles.dropzone}>
            <span className={styles.fileIcon} aria-hidden="true">
              ↑
            </span>
            <strong>{file ? file.name : '클릭해서 mhtml 또는 PDF 파일 선택하기'}</strong>
            <span id="file-help">
              {file
                ? `${(file.size / 1024 / 1024).toFixed(2)} MiB · 선택됨`
                : '확장자 .mhtml(권장) 또는 .pdf · 최대 10 MiB'}
            </span>
          </label>
          {file && (
            <button
              className={styles.remove}
              type="button"
              disabled={busy}
              onClick={() => {
                setFile(null);
                if (fileRef.current) fileRef.current.value = '';
              }}
            >
              선택 취소
            </button>
          )}
          {error && (
            <div className={styles.error} role="alert">
              <strong>업로드 실패</strong>
              <p>{error.message}</p>
              {error.guide && <p>{error.guide}</p>}
              {error.retryable && <p>잠시 후 같은 파일로 다시 시도해 주세요.</p>}
            </div>
          )}
          <div className={styles.actions}>
            <span className={styles.status} aria-live="polite">
              {busy
                ? '파일을 분석하고 있습니다…'
                : file
                  ? '파일이 준비되었습니다.'
                  : 'mhtml 또는 PDF 파일을 먼저 선택해 주세요.'}
            </span>
            <Button type="submit" disabled={!file || busy}>
              {busy ? '분석 중…' : '이수내역 분석하기 →'}
            </Button>
          </div>
        </section>
        <section className={styles.howto} aria-labelledby="upload-howto-title">
          <h2 id="upload-howto-title">파일 준비: 성적조회 페이지를 mhtml로 저장하기 (권장)</h2>
          <ol className={styles.steps}>
            <li>Chrome 또는 Edge에서 KLAS에 로그인해 성적조회 페이지를 엽니다.</li>
            <li>
              Ctrl+S(다른 이름으로 저장)를 누르고 파일 형식을 &quot;웹페이지, 단일
              파일(*.mhtml)&quot;로 골라 저장합니다.
            </li>
            <li>저장한 .mhtml 파일을 위에서 선택합니다.</li>
          </ol>
          <p className={styles.note}>
            mhtml에는 학정번호가 들어 있어 과목을 번호로 찾습니다. 이수내역 PDF에는 학정번호가 없어
            과목명으로만 찾으므로, 다음 단계에서 직접 확인할 과목이 더 많을 수 있습니다.
            Safari·Firefox 저장본은 아직 지원하지 않습니다.
          </p>
        </section>
        <section className={styles.notes} aria-labelledby="upload-info-title">
          <h2 id="upload-info-title">업로드 전 확인</h2>
          <ul>
            <li>
              성적조회 mhtml과 이수내역 PDF만 지원합니다. 공학인증점검표는 지원 대상이 아닙니다.
            </li>
            <li>올린 파일과 추출된 이수과목은 서버에 영구 저장하지 않습니다.</li>
            <li>파싱 결과가 틀릴 수 있으므로 다음 단계에서 과목을 꼭 검수해 주세요.</li>
            {apiConfig.mode === 'mock' && (
              <li>
                지금은 가상 응답 모드입니다. 업로드한 파일 내용과 관계없이 가상 과목 목록이
                표시됩니다.
              </li>
            )}
          </ul>
        </section>
      </form>
    </div>
  );
}
