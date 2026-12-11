import { useMemo, useState } from 'react';
import { formatDate, formatPrice, groupBySection } from '../utils';

function PriceHistory({ prices }) {
  const sorted = [...prices].sort((a, b) => (a.date || '').localeCompare(b.date || ''));
  return (
    <div className="price-history">
      {sorted.map((p, i) => (
        <span key={i}>
          {i > 0 && ' → '}
          {p.date ? `${formatDate(p.date).slice(2, 7)} ` : ''}
          {formatPrice(p.price)}
        </span>
      ))}
    </div>
  );
}

function MenuRow({ item }) {
  const [open, setOpen] = useState(false);
  const hasDetail = item.price_changed || item.variants?.length > 0;
  return (
    <li className={`menu-row ${open ? 'open' : ''}`}>
      <button type="button" className="menu-line" onClick={() => hasDetail && setOpen(!open)} aria-expanded={open}>
        <span className="menu-name">
          {item.name}
          {item.price_changed && <span className="tag tag-warn">가격 변동</span>}
          {item.seen_count >= 2 && !item.price_changed && <span className="tag tag-ok">{item.seen_count}장 일치</span>}
        </span>
        <span className="menu-dots" aria-hidden />
        <span className="menu-price">{item.price ? formatPrice(item.price) : item.note || '가격 미확인'}</span>
      </button>
      {item.variants?.length > 0 && (
        <div className="variants">
          {item.variants.map((v) => (
            <span key={v.label} className="variant">
              {v.label} <b>{formatPrice(v.price)}</b>
            </span>
          ))}
        </div>
      )}
      {open && item.price_changed && <PriceHistory prices={item.prices_seen || []} />}
    </li>
  );
}

export default function MenuBoard({ menu }) {
  const [filter, setFilter] = useState('');
  const items = useMemo(() => menu?.menu || [], [menu]);
  const groups = useMemo(() => {
    const q = filter.trim();
    const filtered = q ? items.filter((m) => m.name.includes(q)) : items;
    return groupBySection(filtered, menu?.sections || []);
  }, [items, filter, menu]);

  if (!items.length) return null;

  return (
    <div className="menu-board">
      {(menu.hours || menu.closed_days || menu.price_range) && (
        <dl className="menu-meta">
          {menu.price_range && (
            <div>
              <dt>가격대</dt>
              <dd>{formatPrice(menu.price_range[0])} ~ {formatPrice(menu.price_range[1])}</dd>
            </div>
          )}
          {menu.hours && (
            <div>
              <dt>영업시간</dt>
              <dd>{menu.hours}</dd>
            </div>
          )}
          {menu.closed_days && (
            <div>
              <dt>휴무</dt>
              <dd>{menu.closed_days}</dd>
            </div>
          )}
        </dl>
      )}

      {items.length > 8 && (
        <input className="menu-filter" placeholder={`메뉴 ${items.length}개 중 찾기`} value={filter} onChange={(e) => setFilter(e.target.value)} />
      )}

      {groups.map((g) => (
        <section key={g.section} className="menu-section">
          <h4>{g.section}</h4>
          <ul>
            {g.items.map((item) => (
              <MenuRow key={item.name} item={item} />
            ))}
          </ul>
        </section>
      ))}
      {groups.length === 0 && <p className="muted">'{filter}' 메뉴가 없어요.</p>}
    </div>
  );
}
