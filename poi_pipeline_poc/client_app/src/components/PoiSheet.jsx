import { useRef, useState } from 'react';
import { Camera, ExternalLink, Phone, Sparkles, X, Loader2 } from 'lucide-react';
import MenuBoard from './MenuBoard';
import SourceGallery from './SourceGallery';
import { formatDate, freshness } from '../utils';

export default function PoiSheet({ poi, detail, activeTask, onClose, onCollect, onUpload }) {
  const [tab, setTab] = useState('menu');
  const fileRef = useRef(null);

  const menu = detail?.menu;
  const items = menu?.menu || [];
  const sources = detail?.sources || [];
  const parsedCount = sources.filter((s) => s.status === 'parsed').length;
  const fresh = freshness(menu?.last_photo_date);
  const busy = Boolean(activeTask);
  const progress = activeTask?.progress;
  const category = (detail?.category || poi?.category || '').split(' > ').slice(-1)[0];

  return (
    <aside className="sheet" aria-label={`${poi?.name} 상세`}>
      <div className="sheet-handle" />
      <header className="sheet-head">
        <div>
          <h2>{detail?.name || poi?.name}</h2>
          <p className="sheet-sub">
            {category && <span className="chip">{category}</span>}
            {detail?.address && <span>{detail.address}</span>}
          </p>
        </div>
        <button className="icon-btn" onClick={onClose} aria-label="닫기">
          <X size={20} />
        </button>
      </header>

      {(detail?.phone || detail?.place_url) && (
        <div className="sheet-links">
          {detail.phone && (
            <a href={`tel:${detail.phone}`}>
              <Phone size={14} /> {detail.phone}
            </a>
          )}
          {detail.place_url && (
            <a href={detail.place_url} target="_blank" rel="noreferrer noopener">
              <ExternalLink size={14} /> 카카오맵에서 보기
            </a>
          )}
        </div>
      )}

      {items.length > 0 && (
        <div className={`fresh fresh-${fresh.level}`}>
          <strong>{fresh.label}</strong>
          <span>
            사진 {parsedCount || menu.parsed_image_count}장에서 메뉴 {items.length}개 정리
            {menu.last_photo_date && ` · 최근 사진 ${formatDate(menu.last_photo_date)}`}
          </span>
        </div>
      )}

      {busy && (
        <div className="progress" role="status">
          <Loader2 size={16} className="spin" />
          <span>{progress?.message || 'AI가 사진을 읽는 중'}</span>
          {progress?.total > 0 && (
            <div className="bar">
              <i style={{ width: `${Math.round((progress.done / progress.total) * 100)}%` }} />
            </div>
          )}
        </div>
      )}

      <nav className="tabs">
        <button className={tab === 'menu' ? 'on' : ''} onClick={() => setTab('menu')}>
          메뉴판 {items.length > 0 && <small>{items.length}</small>}
        </button>
        <button className={tab === 'sources' ? 'on' : ''} onClick={() => setTab('sources')}>
          사진 출처 {sources.length > 0 && <small>{sources.length}</small>}
        </button>
      </nav>

      <div className="sheet-body">
        {!detail && <p className="muted">불러오는 중…</p>}
        {detail && tab === 'menu' &&
          (items.length ? (
            <MenuBoard menu={menu} />
          ) : (
            <div className="empty">
              <Sparkles size={28} />
              <p>
                아직 정리된 메뉴판이 없어요.
                <br />
                블로그·리뷰에 올라온 메뉴판 사진을 찾아 AI가 읽어 드릴게요.
              </p>
            </div>
          ))}
        {detail && tab === 'sources' && <SourceGallery sources={sources} />}
      </div>

      <footer className="sheet-actions">
        <button className="btn primary" disabled={busy} onClick={onCollect}>
          <Sparkles size={18} />
          {busy ? '분석 중…' : items.length ? '최신 사진 다시 찾기' : '리뷰 사진에서 메뉴 찾기'}
        </button>
        <button className="btn" disabled={busy} onClick={() => fileRef.current?.click()}>
          <Camera size={18} /> 사진 올리기
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) onUpload(file);
            e.target.value = '';
          }}
        />
      </footer>
      <p className="disclaimer">리뷰·블로그 사진을 AI가 읽어 정리한 정보예요. 실제 가격과 다를 수 있어요.</p>
    </aside>
  );
}
