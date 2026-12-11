import { useRef, useState } from 'react';
import { Search, X, MapPin } from 'lucide-react';

/**
 * 카카오 장소검색(JS SDK services 라이브러리)으로 실제 식당을 찾는다.
 * 별도 서버 키 없이 지도 SDK 키만으로 동작.
 */
export default function SearchBar({ map, onPick }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef(null);

  const search = (e) => {
    e?.preventDefault();
    const q = query.trim();
    if (!q || !window.kakao?.maps?.services) return;
    setLoading(true);
    const places = new window.kakao.maps.services.Places();
    const options = map ? { location: map.getCenter(), size: 15 } : { size: 15 };
    places.keywordSearch(
      q,
      (data, status) => {
        setLoading(false);
        const ok = status === window.kakao.maps.services.Status.OK;
        // 음식점(FD6) · 카페(CE7) 우선 정렬
        const sorted = ok
          ? [...data].sort((a, b) => Number(!['FD6', 'CE7'].includes(a.category_group_code)) - Number(!['FD6', 'CE7'].includes(b.category_group_code)))
          : [];
        setResults(sorted);
        setOpen(true);
      },
      options,
    );
  };

  const pick = (place) => {
    setOpen(false);
    setQuery(place.place_name);
    inputRef.current?.blur();
    onPick(place);
  };

  return (
    <div className="search">
      <form className="search-box" onSubmit={search}>
        <Search size={18} className="search-icon" />
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onFocus={() => results.length && setOpen(true)}
          placeholder="식당 이름 검색 (예: 속초 만석닭강정)"
          enterKeyHint="search"
        />
        {query && (
          <button type="button" className="icon-btn" aria-label="지우기" onClick={() => { setQuery(''); setResults([]); setOpen(false); }}>
            <X size={16} />
          </button>
        )}
      </form>

      {open && (
        <ul className="search-results" role="listbox">
          {loading && <li className="search-empty">검색 중…</li>}
          {!loading && results.length === 0 && <li className="search-empty">검색 결과가 없어요.</li>}
          {results.map((p) => (
            <li key={p.id}>
              <button type="button" onClick={() => pick(p)}>
                <MapPin size={15} />
                <span className="sr-name">{p.place_name}</span>
                <span className="sr-cat">{p.category_name?.split(' > ').slice(-1)[0]}</span>
                <span className="sr-addr">{p.road_address_name || p.address_name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
