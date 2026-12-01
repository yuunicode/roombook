import { useEffect, useMemo, useRef, useState } from 'react';
import { addWeeks } from 'date-fns';
import {
  ReservationDialog,
  ReservationStatusDialog,
  WeeklyTimetable,
  type ReservationDraft,
  type TimetableReservation,
} from '../components';
import { NoticeBanner } from '../components/NoticeBanner';
import { openReservationEvents } from '../api';
import { useAppState } from '../stores';

function roundToNearestHalfHour(date: Date) {
  const rounded = new Date(date);
  const minutes = rounded.getMinutes();
  if (minutes < 30) {
    rounded.setMinutes(30, 0, 0);
  } else {
    rounded.setHours(rounded.getHours() + 1, 0, 0, 0);
  }
  return rounded;
}

const WEEKDAY_SHORT = ['일', '월', '화', '수', '목', '금', '토'];

function isSameDay(a: Date, b: Date) {
  return a.toDateString() === b.toDateString();
}

function formatMeetingWhen(start: Date, now: Date) {
  const time = start.toLocaleTimeString('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
  if (isSameDay(start, now)) return `오늘 ${time}`;
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (isSameDay(start, tomorrow)) return `내일 ${time}`;
  return `${start.getMonth() + 1}/${start.getDate()}(${WEEKDAY_SHORT[start.getDay()]}) ${time}`;
}

function formatRelative(start: Date, now: Date) {
  const minutes = Math.round((start.getTime() - now.getTime()) / 60000);
  if (minutes < 60) return `${Math.max(minutes, 1)}분 후`;
  if (minutes < 24 * 60) {
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    return rest ? `${hours}시간 ${rest}분 후` : `${hours}시간 후`;
  }
  return '';
}

function rangesOverlap(startA: Date, endA: Date, startB: Date, endB: Date) {
  return startA < endB && startB < endA;
}

function TimetablePage() {
  const {
    userEmail,
    isLoggedIn,
    users,
    rooms,
    reservations,
    addReservation,
    reloadReservations,
    updateReservation,
    deleteReservation,
  } = useAppState();

  const [calendarDate, setCalendarDate] = useState(new Date());
  const [reservationRoomId, setReservationRoomId] = useState<string>('');
  const [isReservationOpen, setIsReservationOpen] = useState(false);
  const [isReservationStatusOpen, setIsReservationStatusOpen] = useState(false);
  const [reservationStart, setReservationStart] = useState<Date>(
    roundToNearestHalfHour(new Date())
  );
  const [reservationEnd, setReservationEnd] = useState<Date>(
    new Date(roundToNearestHalfHour(new Date()).getTime() + 60 * 60 * 1000)
  );
  const [startWithEmptyTimeSelection, setStartWithEmptyTimeSelection] = useState(false);
  const [selectedReservationId, setSelectedReservationId] = useState<string | null>(null);
  const [isUpNextOpen, setIsUpNextOpen] = useState(false);
  const upNextRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isUpNextOpen) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (!upNextRef.current?.contains(event.target as Node)) setIsUpNextOpen(false);
    };
    document.addEventListener('pointerdown', handlePointerDown);
    return () => document.removeEventListener('pointerdown', handlePointerDown);
  }, [isUpNextOpen]);

  const roomOptions = rooms.map((room) => ({
    id: room.id,
    name: room.name,
    capacity: `${room.capacity}명`,
    icon: 'room' as const,
  }));

  // 화면은 '전체 보기' 하나만 쓴다: 날짜마다 회의실별 칸으로 나눠 모든 회의실을 함께 보여준다.
  const isAllRooms = roomOptions.length > 1;
  const currentRoomId = roomOptions[0]?.id;
  const normalizedUserEmail = userEmail.toLowerCase();
  const markedReservations = useMemo(
    () =>
      reservations.map((item) => ({
        ...item,
        isMine:
          item.creatorEmail.toLowerCase() === normalizedUserEmail ||
          item.attendees.some((attendee) => attendee.email.toLowerCase() === normalizedUserEmail),
      })),
    [reservations, normalizedUserEmail]
  );
  const visibleReservations = isAllRooms
    ? markedReservations
    : markedReservations.filter((item) => item.roomId === currentRoomId);
  const calendarRooms = useMemo(
    () => rooms.map((room) => ({ id: room.id, name: room.name })),
    [rooms]
  );
  const currentUser = useMemo(
    () => users.find((user) => user.email.toLowerCase() === userEmail.toLowerCase()) ?? null,
    [users, userEmail]
  );
  const selectedReservation = useMemo(
    () =>
      selectedReservationId
        ? (reservations.find((item) => item.id === selectedReservationId) ?? null)
        : null,
    [reservations, selectedReservationId]
  );

  // '다음 회의' 남은 시간 표시를 위해 1분마다 현재 시각을 갱신한다.
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60 * 1000);
    return () => window.clearInterval(timer);
  }, []);

  // 아직 끝나지 않은 7일 안의 내 회의 (진행 중 포함)
  const upcomingEvents = useMemo(() => {
    if (!isLoggedIn) return [];
    const limit = new Date(now);
    limit.setDate(limit.getDate() + 7);
    return markedReservations
      .filter((item) => item.isMine && item.end > now && item.start < limit)
      .sort((a, b) => a.start.getTime() - b.start.getTime());
  }, [isLoggedIn, markedReservations, now]);
  const nextMeeting = upcomingEvents[0] ?? null;

  useEffect(() => {
    if (!isLoggedIn) return;
    let isActive = true;
    let isReloading = false;
    let needsReload = false;

    const syncReservations = async () => {
      if (!isActive) return;
      if (isReloading) {
        needsReload = true;
        return;
      }

      isReloading = true;
      try {
        await reloadReservations();
      } finally {
        isReloading = false;
        if (needsReload) {
          needsReload = false;
          void syncReservations();
        }
      }
    };

    void syncReservations();

    const eventSource = openReservationEvents();
    const handleReservationEvent = () => {
      void syncReservations();
    };
    const handleFocus = () => {
      void syncReservations();
    };

    eventSource.addEventListener('reservation', handleReservationEvent);
    window.addEventListener('focus', handleFocus);

    return () => {
      isActive = false;
      eventSource.removeEventListener('reservation', handleReservationEvent);
      eventSource.close();
      window.removeEventListener('focus', handleFocus);
    };
  }, [isLoggedIn, reloadReservations]);

  const handleOpenReservationFromGrid = (start: Date, end: Date, slotRoomId?: string) => {
    const roomId = slotRoomId ?? currentRoomId;
    if (!roomId) return;
    const hasConflict = reservations.some(
      (item) =>
        item.roomId === roomId &&
        item.id !== selectedReservationId &&
        rangesOverlap(item.start, item.end, start, end)
    );
    if (hasConflict) {
      alert('이미 예약된 시간대입니다.');
      return;
    }
    setReservationRoomId(roomId);
    setReservationStart(start);
    setReservationEnd(end);
    setStartWithEmptyTimeSelection(false);
    setIsReservationOpen(true);
  };

  const handleOpenReservationStatus = (reservation: TimetableReservation) => {
    setSelectedReservationId(reservation.id);
    setIsReservationStatusOpen(true);
  };

  const handleOpenReservationFromPlus = () => {
    const today = new Date();
    today.setHours(9, 0, 0, 0);
    setReservationStart(today);
    setReservationEnd(new Date(today.getTime() + 60 * 60 * 1000));
    setReservationRoomId(currentRoomId ?? '');
    setStartWithEmptyTimeSelection(false);
    setIsReservationOpen(true);
  };

  const isSlotBlocked = (start: Date, end: Date, slotRoomId?: string) => {
    const roomId = slotRoomId ?? currentRoomId;
    if (!roomId) return false;
    return reservations.some(
      (item) => item.roomId === roomId && rangesOverlap(item.start, item.end, start, end)
    );
  };

  const handleConfirmReservation = async (draft: ReservationDraft) => {
    if (!draft.roomId) return;
    if (
      reservations.some(
        (r) => r.roomId === draft.roomId && rangesOverlap(r.start, r.end, draft.start, draft.end)
      )
    ) {
      alert('중복된 예약이 있습니다.');
      return;
    }
    try {
      await addReservation(draft, draft.roomId);
      setIsReservationOpen(false);
    } catch (error) {
      try {
        await reloadReservations();
      } catch {
        // ignore refresh failure and keep showing original reservation failure message
      }
      const message = error instanceof Error ? error.message : '예약 생성에 실패했습니다.';
      if (message.includes('이미 해당 시간대에 예약이 존재합니다') || message.includes('중복')) {
        alert(
          '다른 사용자가 먼저 예약했습니다. 최신 예약 현황을 반영했습니다. 시간을 다시 선택해 주세요.'
        );
        return;
      }
      alert(message);
    }
  };

  return (
    <div className="timetable-page-container">
      <NoticeBanner />
      <section className="timetable-main">
        <div className="calendar-control-row">
          <div className="page-view-controls">
            <div className="week-nav" role="group" aria-label="주 이동">
              <button
                className="week-nav-button week-nav-arrow"
                aria-label="이전 주"
                title="이전 주"
                onClick={() => setCalendarDate((prev) => addWeeks(prev, -1))}
              >
                ‹
              </button>
              <button className="week-nav-button" onClick={() => setCalendarDate(new Date())}>
                Today
              </button>
              <button
                className="week-nav-button week-nav-arrow"
                aria-label="다음 주"
                title="다음 주"
                onClick={() => setCalendarDate((prev) => addWeeks(prev, 1))}
              >
                ›
              </button>
            </div>
          </div>
          <div className="page-nav-only">
            <div className="upnext-wrapper" ref={upNextRef}>
              {nextMeeting ? (
                <button
                  className={`next-meeting-chip${nextMeeting.start <= now ? ' is-ongoing' : ''}`}
                  title="다음 내 회의 상세 보기"
                  onClick={() => handleOpenReservationStatus(nextMeeting)}
                >
                  <span className="next-meeting-label">
                    {nextMeeting.start <= now ? '진행 중' : '다음 회의'}
                  </span>
                  <span className="next-meeting-time">
                    {formatMeetingWhen(nextMeeting.start, now)}
                  </span>
                  <span className="next-meeting-title">{nextMeeting.title}</span>
                  <span className="next-meeting-room">· {nextMeeting.roomName}</span>
                  {nextMeeting.start > now && (
                    <span className="next-meeting-relative">
                      {formatRelative(nextMeeting.start, now)}
                    </span>
                  )}
                </button>
              ) : (
                <span className="next-meeting-chip is-empty">예정된 내 회의 없음</span>
              )}
              <button
                className={`upnext-toggle ${isUpNextOpen ? 'active' : ''}`}
                aria-label="내 일정 전체 보기"
                onClick={() => setIsUpNextOpen((prev) => !prev)}
              >
                내 일정
                <span className="upnext-count">{upcomingEvents.length}</span>
              </button>
              {isUpNextOpen && (
                <div className="upnext-popover">
                  <p className="upnext-popover-title">7일 안에 참석하는 회의</p>
                  {upcomingEvents.length > 0 ? (
                    <div className="upcoming-list">
                      {upcomingEvents.map((event) => (
                        <button
                          key={event.id}
                          className="upcoming-item-card"
                          onClick={() => {
                            setIsUpNextOpen(false);
                            handleOpenReservationStatus(event);
                          }}
                        >
                          <p className="upcoming-item-time">
                            {event.start.toLocaleDateString('ko-KR', {
                              month: '2-digit',
                              day: '2-digit',
                              weekday: 'short',
                            })}
                            ,{' '}
                            {event.start.toLocaleTimeString('ko-KR', {
                              hour: '2-digit',
                              minute: '2-digit',
                              hour12: false,
                            })}
                            {' · '}
                            {event.roomName}
                          </p>
                          <p className="upcoming-item-title">{event.title}</p>
                          <p className="upcoming-item-attendees">
                            {event.attendees.map((attendee) => attendee.name).join(', ') ||
                              '참석자 없음'}
                          </p>
                        </button>
                      ))}
                    </div>
                  ) : (
                    <p className="upcoming-empty">예정된 회의가 없습니다.</p>
                  )}
                </div>
              )}
            </div>
            <button className="add-reservation-button" onClick={handleOpenReservationFromPlus}>
              + 예약
            </button>
          </div>
        </div>

        <WeeklyTimetable
          reservations={visibleReservations}
          currentDate={calendarDate}
          onNavigate={setCalendarDate}
          onSelectSlot={handleOpenReservationFromGrid}
          onSelectReservation={handleOpenReservationStatus}
          isSlotBlocked={isSlotBlocked}
          rooms={isAllRooms ? calendarRooms : undefined}
        />
      </section>

      <ReservationDialog
        isOpen={isReservationOpen}
        initialStart={reservationStart}
        initialEnd={reservationEnd}
        startWithEmptyTimeSelection={startWithEmptyTimeSelection}
        currentUser={currentUser}
        users={users}
        rooms={calendarRooms}
        initialRoomId={reservationRoomId || currentRoomId || ''}
        occupiedRanges={reservations.map((item) => ({
          roomId: item.roomId,
          start: item.start,
          end: item.end,
        }))}
        onClose={() => setIsReservationOpen(false)}
        onConfirm={handleConfirmReservation}
      />
      <ReservationStatusDialog
        isOpen={isReservationStatusOpen}
        reservation={selectedReservation}
        currentUser={currentUser}
        users={users}
        rooms={rooms}
        occupiedRanges={reservations.map((item) => ({
          id: item.id,
          roomId: item.roomId,
          start: item.start,
          end: item.end,
        }))}
        onClose={() => setIsReservationStatusOpen(false)}
        onSave={updateReservation}
        onDelete={deleteReservation}
      />
    </div>
  );
}

export default TimetablePage;
