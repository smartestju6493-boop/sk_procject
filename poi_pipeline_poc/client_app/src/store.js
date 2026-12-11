import { create } from 'zustand';

let toastSeq = 0;

const useStore = create((set) => ({
  // 지도에 표시할 가게 (BBox 조회 결과)
  pois: [],
  setPois: (pois) => set({ pois }),

  // 선택된 가게 + 상세(메뉴판/출처)
  selectedId: null,
  detail: null,
  select: (poiId) => set({ selectedId: poiId, detail: null }),
  setDetail: (detail) => set({ detail }),
  clearSelection: () => set({ selectedId: null, detail: null }),

  // 비동기 작업 { task_id: { kind, status, progress, poi_id, poi_name, result } }
  tasks: {},
  updateTask: (taskId, data) =>
    set((s) => ({ tasks: { ...s.tasks, [taskId]: { ...s.tasks[taskId], ...data } } })),

  // 지도 재조회 트리거
  refreshKey: 0,
  bumpRefresh: () => set((s) => ({ refreshKey: s.refreshKey + 1 })),

  // 토스트 알림
  toasts: [],
  pushToast: (message, tone = 'info') => {
    const id = ++toastSeq;
    set((s) => ({ toasts: [...s.toasts, { id, message, tone }] }));
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), 4500);
  },
}));

export default useStore;
