// <select> 값(문자열)을 API 값으로 바꾸는 함수. 빈 값·알 수 없는 값은 추정하지 않고 null을 돌려준다.
import type { Program, SubMajor } from '../types/api';

export function parseProgram(value: string): Program | null {
  const normalized = value.trim().toLowerCase().replace(/\s+/g, '');
  if (['일반', '일반프로그램', 'general'].includes(normalized)) return 'general';
  if (['공학', '공학프로그램', 'engineering'].includes(normalized)) return 'engineering';
  return null;
}

export function parseSubMajor(value: string): SubMajor | null {
  const normalized = value.trim().toLowerCase().replace(/\s+/g, '');
  if (['ai', '인공지능', '인공지능전공'].includes(normalized)) return 'ai';
  if (['sw', 'software', '소프트웨어', '소프트웨어전공'].includes(normalized)) return 'software';
  return null;
}
