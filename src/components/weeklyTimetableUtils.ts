import type { TimetableReservation } from './WeeklyTimetable';

// 내 회의(예약자/참석자)는 파스텔 블루 블럭 + 왼쪽 포인트 선, 나머지는 연한 회색 블럭으로 구분한다.
const MY_EVENT_STYLE = {
  backgroundColor: '#e1e7fa',
  border: '1px solid #c5cff2',
  borderLeft: '3px solid #6b81d3',
  color: '#27325a',
};
const OTHER_EVENT_STYLE = {
  backgroundColor: '#f3f4f6',
  border: '1px solid #e1e4e9',
  color: '#4a515c',
};

function getReservationEventStyle(event: TimetableReservation) {
  const palette = event.isMine ? MY_EVENT_STYLE : OTHER_EVENT_STYLE;
  return {
    className: event.isMine ? 'is-mine' : undefined,
    style: {
      ...palette,
      borderRadius: '4px',
      boxShadow: 'none',
    },
  };
}

function getReservationOwnerName(creatorName: string, creatorEmail: string) {
  const normalizedName = creatorName.trim();
  if (normalizedName) {
    return normalizedName;
  }

  const normalizedEmail = creatorEmail.trim();
  if (!normalizedEmail) {
    return '예약자 미정';
  }
  return normalizedEmail.split('@')[0] ?? normalizedEmail;
}

export { getReservationEventStyle, getReservationOwnerName };
