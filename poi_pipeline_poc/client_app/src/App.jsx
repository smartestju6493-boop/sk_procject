import { useCallback, useEffect, useRef, useState } from 'react';
import { CustomOverlayMap, Map, useKakaoLoader } from 'react-kakao-maps-sdk';
import { Loader2 } from 'lucide-react';
import useStore from './store';
import SearchBar from './components/SearchBar';
import PoiSheet from './components/PoiSheet';
import {
  errorMessage,
  fetchHealth,
  fetchPoiDetail,
  fetchPoisInBounds,
  fetchTask,
  startCollect,
  uploadMenuPhoto,
  upsertPoi,
} from './api';
import { formatShortPrice } from './utils';
import './App.css';

const KAKAO_APP_KEY = import.meta.env.VITE_KAKAO_APP_KEY || 'fc8939d7f2a16a8ad14bc28cd3fd82ab';
const DEFAULT_CENTER = { lat: 38.207, lng: 128.591 }; // 속초 시청 부근
const POLL_MS = 2500;

function PoiPin({ poi, selected, onClick }) {
  const min = poi.summary?.price_range?.[0];
  return (
    <CustomOverlayMap position={{ lat: poi.lat, lng: poi.lng }} yAnchor={1.15} zIndex={selected ? 10 : poi.has_menu ? 2 : 1} clickable>
      <button type="button" className={`pin ${poi.has_menu ? 'has-menu' : ''} ${selected ? 'selected' : ''}`} onClick={onClick}>
        <span className="pin-name">{poi.name}</span>
        {poi.has_menu && <span className="pin-badge">{min ? `${formatShortPrice(min)}~` : `메뉴 ${poi.summary.item_count}`}</span>}
      </button>
    </CustomOverlayMap>
  );
}

export default function App() {
  const [loading, error] = useKakaoLoader({ appkey: KAKAO_APP_KEY, libraries: ['services', 'clusterer'] });
  const { pois, setPois, selectedId, detail, select, setDetail, clearSelection, tasks, updateTask, refreshKey, bumpRefresh, toasts, pushToast } =
    useStore();
  const [map, setMap] = useState(null);
  const [backendDown, setBackendDown] = useState(false);

  // ---------------------------------------------------------------- 지도 BBox 조회 (이동이 멈출 때마다)
  const loadPois = useCallback(
    (m) => {
      if (!m) return;
      const b = m.getBounds();
      const sw = b.getSouthWest();
      const ne = b.getNorthEast();
      fetchPoisInBounds({ sw_lat: sw.getLat(), sw_lng: sw.getLng(), ne_lat: ne.getLat(), ne_lng: ne.getLng() })
        .then((data) => {
          setPois(data);
          setBackendDown(false);
        })
        .catch(() => setBackendDown(true));
    },
    [setPois],
  );

  const idleTimer = useRef(null);
  const handleIdle = (m) => {
    clearTimeout(idleTimer.current);
    idleTimer.current = setTimeout(() => loadPois(m), 250);
  };

  useEffect(() => {
    if (map) loadPois(map);
  }, [map, refreshKey, loadPois]);

  useEffect(() => {
    fetchHealth()
      .then((h) => {
        if (!h.ollama) pushToast('Ollama가 꺼져 있어요. 사진 분석 전에 ollama serve 를 실행하세요.', 'warn');
        else if (h.ollama_model_ready === false) pushToast(`Ollama에 ${h.ollama_model} 모델이 없어요 (ollama pull ${h.ollama_model}).`, 'warn');
        if (!h.naver_keys) pushToast('.env 에 네이버 검색 API 키가 없어 리뷰 사진 자동 수집을 쓸 수 없어요.', 'warn');
      })
      .catch(() => setBackendDown(true));
  }, [pushToast]);

  // ---------------------------------------------------------------- 상세 조회
  const loadDetail = useCallback(
    (poiId) =>
      fetchPoiDetail(poiId)
        .then((d) => {
          if (useStore.getState().selectedId !== poiId) return;
          setDetail(d);
          d.active_tasks?.forEach((t) => updateTask(t.task_id, { ...t, poi_id: poiId, status: 'processing' }));
        })
        .catch((e) => pushToast(`가게 정보를 불러오지 못했어요: ${errorMessage(e)}`, 'error')),
    [setDetail, updateTask, pushToast],
  );

  const openPoi = (poiId) => {
    select(poiId);
    loadDetail(poiId);
  };

  // 검색 결과 선택 → 서버에 가게 등록 → 지도 이동 → 상세 열기
  const handlePick = async (place) => {
    const poi = {
      poi_id: `kakao_${place.id}`,
      name: place.place_name,
      lat: Number(place.y),
      lng: Number(place.x),
      category: place.category_name,
      address: place.road_address_name || place.address_name,
      phone: place.phone || null,
      place_url: place.place_url,
      source: 'kakao',
    };
    try {
      await upsertPoi(poi);
      if (map) {
        map.setLevel(Math.min(map.getLevel(), 4));
        map.panTo(new window.kakao.maps.LatLng(poi.lat, poi.lng));
      }
      setPois([...pois.filter((p) => p.poi_id !== poi.poi_id), { ...poi, has_menu: false }]);
      openPoi(poi.poi_id);
    } catch (e) {
      pushToast(`가게를 등록하지 못했어요: ${errorMessage(e)}`, 'error');
    }
  };

  // ---------------------------------------------------------------- 작업 시작
  const selectedPoi = pois.find((p) => p.poi_id === selectedId) || (detail && detail.poi_id === selectedId ? detail : null);

  const handleCollect = async () => {
    if (!selectedPoi) return;
    try {
      const res = await startCollect(selectedPoi.poi_id);
      updateTask(res.task_id, { kind: 'collect', status: 'pending', poi_id: selectedPoi.poi_id, poi_name: selectedPoi.name, progress: { message: '대기 중' } });
      pushToast('블로그·리뷰에서 메뉴판 사진을 찾고 있어요. 사진 1장당 30초~1분 걸려요.');
    } catch (e) {
      pushToast(`수집을 시작하지 못했어요: ${errorMessage(e)}`, 'error');
    }
  };

  const handleUpload = async (file) => {
    if (!selectedPoi) return;
    try {
      const res = await uploadMenuPhoto(selectedPoi, file);
      updateTask(res.task_id, { kind: 'upload', status: 'pending', poi_id: selectedPoi.poi_id, poi_name: selectedPoi.name, progress: { message: '사진 분석 대기 중' } });
      pushToast('사진을 받았어요! AI가 메뉴판을 읽는 중이에요.');
    } catch (e) {
      pushToast(`업로드 실패: ${errorMessage(e)}`, 'error');
    }
  };

  // ---------------------------------------------------------------- 작업 폴링
  useEffect(() => {
    const active = Object.entries(tasks).filter(([, t]) => t.status === 'pending' || t.status === 'processing');
    if (!active.length) return undefined;
    const id = setInterval(() => {
      active.forEach(([taskId, prev]) => {
        fetchTask(taskId)
          .then((t) => {
            updateTask(taskId, t);
            const poiId = t.poi_id || prev.poi_id;
            if (t.status === 'processing' && poiId === useStore.getState().selectedId && t.progress?.done !== prev.progress?.done) {
              loadDetail(poiId); // 사진이 하나씩 분석될 때마다 출처 목록 갱신
            }
            if (t.status === 'completed') {
              const r = t.result || {};
              const msg =
                t.kind === 'collect'
                  ? r.analyzed
                    ? `${prev.poi_name || '가게'}: 사진 ${r.analyzed}장 분석 → 메뉴 ${r.menu_items}개 정리 완료`
                    : `${prev.poi_name || '가게'}: ${r.message || '새로 찾은 메뉴판 사진이 없어요.'}`
                  : `메뉴판 사진에서 ${r.image_items ?? 0}개 메뉴를 읽었어요!`;
              pushToast(msg, 'ok');
            } else if (t.status === 'error') {
              pushToast(t.result?.error || '분석에 실패했어요.', 'error');
            }
            if (t.status === 'completed' || t.status === 'error') {
              if (poiId === useStore.getState().selectedId) loadDetail(poiId);
              bumpRefresh();
            }
          })
          .catch((e) => {
            if (e?.response?.status === 404) updateTask(taskId, { status: 'error' }); // 서버 재시작 등
          });
      });
    }, POLL_MS);
    return () => clearInterval(id);
  }, [tasks, updateTask, loadDetail, bumpRefresh, pushToast]);

  const activeTask = Object.values(tasks).find((t) => t.poi_id === selectedId && (t.status === 'pending' || t.status === 'processing'));
  const runningCount = Object.values(tasks).filter((t) => t.status === 'pending' || t.status === 'processing').length;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">메뉴렌즈</span>
          <span className="tagline">리뷰 사진으로 찾은 진짜 메뉴판</span>
        </div>
        {runningCount > 0 && (
          <span className="running">
            <Loader2 size={14} className="spin" /> 분석 중 {runningCount}
          </span>
        )}
      </header>

      <SearchBar map={map} onPick={handlePick} />

      <main className="map-wrap">
        {loading && <div className="map-msg">지도를 불러오는 중…</div>}
        {error && (
          <div className="map-msg error">
            <strong>카카오맵을 불러오지 못했어요.</strong>
            <br />① VITE_KAKAO_APP_KEY 가 <b>JavaScript 키</b>인지, ② 카카오 디벨로퍼스 Web 플랫폼에 <b>http://localhost:5173</b> 이 등록됐는지 확인하세요.
          </div>
        )}
        {!loading && !error && (
          <Map center={DEFAULT_CENTER} level={5} style={{ width: '100%', height: '100%' }} onCreate={setMap} onIdle={handleIdle} onClick={clearSelection}>
            {pois.map((poi) => (
              <PoiPin key={poi.poi_id} poi={poi} selected={poi.poi_id === selectedId} onClick={() => openPoi(poi.poi_id)} />
            ))}
          </Map>
        )}
        {backendDown && <div className="banner">백엔드(127.0.0.1:8000)에 연결할 수 없어요. <code>python api_server.py</code> 를 실행하세요.</div>}
      </main>

      {selectedId && (
        <PoiSheet
          key={selectedId}
          poi={selectedPoi}
          detail={detail}
          activeTask={activeTask}
          onClose={clearSelection}
          onCollect={handleCollect}
          onUpload={handleUpload}
        />
      )}

      <div className="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.tone}`}>
            {t.message}
          </div>
        ))}
      </div>
    </div>
  );
}
