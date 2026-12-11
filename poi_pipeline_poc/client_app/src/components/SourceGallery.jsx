import { ExternalLink, ImageOff } from 'lucide-react';
import { resolveImageUrl } from '../api';
import { STATUS_LABEL, formatDate } from '../utils';

export default function SourceGallery({ sources }) {
  if (!sources?.length) {
    return <p className="muted">아직 분석한 사진이 없어요.</p>;
  }
  return (
    <ul className="sources">
      {sources.map((s) => {
        const thumb = resolveImageUrl(s.thumbnail_url || s.image_url);
        const link = resolveImageUrl(s.image_url);
        return (
          <li key={s.id} className={`source source-${s.status}`}>
            <a href={link || undefined} target="_blank" rel="noreferrer noopener" className="source-thumb">
              {thumb ? (
                <img src={thumb} alt="" loading="lazy" referrerPolicy="no-referrer" onError={(e) => { e.currentTarget.style.display = 'none'; }} />
              ) : (
                <ImageOff size={20} />
              )}
            </a>
            <div className="source-info">
              <span className={`status status-${s.status}`}>
                {STATUS_LABEL[s.status] || s.status}
                {s.status === 'parsed' && ` · ${s.item_count}개`}
              </span>
              <span className="source-title">{s.source === 'user_upload' ? '직접 올린 사진' : s.source_title || '블로그/리뷰 사진'}</span>
              <span className="source-date">{s.photo_date ? formatDate(s.photo_date) : '날짜 미상'}</span>
              {s.reason && s.status !== 'parsed' && <span className="source-reason">{s.reason}</span>}
            </div>
            {link && s.source !== 'user_upload' && (
              <a href={link} target="_blank" rel="noreferrer noopener" className="icon-btn" aria-label="원본 보기">
                <ExternalLink size={15} />
              </a>
            )}
          </li>
        );
      })}
    </ul>
  );
}
