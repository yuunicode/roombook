import { useEffect, useState } from 'react';
import { getNotice, type NoticeDto } from '../api';

const DISMISSED_NOTICE_KEY = 'roombook:dismissed-notice';

// 문구가 바뀌면 다시 보이도록, 닫을 때 문구 자체를 기억한다.
function readDismissedNotice() {
  try {
    return window.localStorage.getItem(DISMISSED_NOTICE_KEY);
  } catch {
    return null;
  }
}

function writeDismissedNotice(message: string) {
  try {
    window.localStorage.setItem(DISMISSED_NOTICE_KEY, message);
  } catch {
    // 저장소를 못 써도 이번 화면에서는 닫힌 상태로 둔다.
  }
}

export function NoticeBanner() {
  const [notice, setNotice] = useState<NoticeDto | null>(null);
  const [isDismissed, setIsDismissed] = useState(false);

  useEffect(() => {
    let isActive = true;
    getNotice()
      .then((result) => {
        if (!isActive) return;
        setNotice(result);
        setIsDismissed(readDismissedNotice() === result.message);
      })
      .catch(() => {
        // 안내 문구를 못 불러와도 예약 화면은 그대로 쓴다.
      });
    return () => {
      isActive = false;
    };
  }, []);

  const message = notice?.message.trim() ?? '';
  if (!message || isDismissed) return null;

  return (
    <div className="notice-banner" role="status">
      <span className="notice-banner-label">안내</span>
      <p className="notice-banner-text">{message}</p>
      <button
        type="button"
        className="notice-banner-close"
        aria-label="안내 닫기"
        onClick={() => {
          writeDismissedNotice(message);
          setIsDismissed(true);
        }}
      >
        ✕
      </button>
    </div>
  );
}
