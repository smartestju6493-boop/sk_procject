export const formatPrice = (n) => (n || n === 0 ? `${Number(n).toLocaleString('ko-KR')}원` : null);

export const formatShortPrice = (n) => {
  if (!n) return '';
  if (n >= 10000) {
    const man = n / 10000;
    return `${Number.isInteger(man) ? man : man.toFixed(1)}만`;
  }
  return `${(n / 1000).toFixed(n % 1000 ? 1 : 0)}천`;
};

export const formatDate = (iso) => (iso ? iso.slice(0, 10).replaceAll('-', '.') : null);

/** 사진 날짜 기준 정보 신선도 */
export const freshness = (iso) => {
  if (!iso) return { level: 'unknown', label: '사진 날짜 미상' };
  const months = (Date.now() - new Date(iso).getTime()) / (1000 * 60 * 60 * 24 * 30.4);
  if (months <= 6) return { level: 'fresh', label: '최근 정보' };
  if (months <= 18) return { level: 'aging', label: `${Math.round(months)}개월 전 사진` };
  return { level: 'stale', label: `${Math.floor(months / 12)}년 이상 지난 사진` };
};

export const STATUS_LABEL = {
  parsed: '메뉴 추출',
  not_menu: '메뉴판 아님',
  rejected: '다른 가게로 판단',
  error: '오류',
  pending: '대기',
};

/** 메뉴를 섹션별로 묶기 (섹션 없는 항목은 '메뉴') */
export const groupBySection = (items, sections = []) => {
  const order = [...sections];
  const groups = new Map();
  for (const item of items) {
    const key = item.section || '메뉴';
    if (!order.includes(key)) order.push(key);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return order.filter((k) => groups.has(k)).map((k) => ({ section: k, items: groups.get(k) }));
};
