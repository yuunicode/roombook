import {
  Calendar,
  Views,
  dateFnsLocalizer,
  type EventProps,
  type Event as CalendarEvent,
  type SlotInfo,
} from 'react-big-calendar';
import { format, getDay, parse, startOfWeek } from 'date-fns';
import { ko } from 'date-fns/locale';
import type { AppUser } from '../stores';
import { getReservationEventStyle } from './weeklyTimetableUtils';

const locales = {
  ko,
};

const localizer = dateFnsLocalizer({
  format,
  parse,
  startOfWeek: (date: Date) => startOfWeek(date, { weekStartsOn: 1 }),
  getDay,
  locales,
});

export type TimetableReservation = CalendarEvent & {
  id: string;
  title: string;
  start: Date;
  end: Date;
  attendees: AppUser[];
  externalAttendees: string;
  agenda: string;
  creatorEmail: string;
  creatorName?: string;
  roomId?: string;
  roomName?: string;
  // 로그인 사용자가 예약자이거나 내부 참석자인 회의
  isMine?: boolean;
};

type TimetableRoom = {
  id: string;
  name: string;
};

type WeeklyTimetableProps = {
  reservations: TimetableReservation[];
  currentDate: Date;
  onNavigate: (nextDate: Date) => void;
  onSelectSlot: (start: Date, end: Date, roomId?: string) => void;
  onSelectReservation?: (reservation: TimetableReservation) => void;
  isSlotBlocked?: (start: Date, end: Date, roomId?: string) => boolean;
  // 지정하면 날짜마다 회의실별 칸으로 나눠 보여준다(전체 보기). 칸이 좁아 블럭에는 제목만 표시한다.
  rooms?: TimetableRoom[];
};

function CompactEventCard({ event }: EventProps<TimetableReservation>) {
  return (
    <div className="weekly-event-card compact" title={event.title}>
      <p className="weekly-event-title">{event.title}</p>
    </div>
  );
}

function WeeklyEventCard({ event }: EventProps<TimetableReservation>) {
  const attendeeNames = (event.attendees ?? []).map((attendee) => attendee.name);
  const participantLine = attendeeNames.join(', ');
  const isCompactEvent =
    event.start instanceof Date &&
    event.end instanceof Date &&
    event.end.getTime() - event.start.getTime() <= 30 * 60 * 1000;
  const titleLine = event.title;

  return (
    <div className="weekly-event-card">
      <p className="weekly-event-title">{titleLine}</p>
      {!isCompactEvent ? (
        <p className="weekly-event-attendees">{participantLine || '참석자 없음'}</p>
      ) : null}
    </div>
  );
}

function WeeklyTimetable({
  reservations,
  currentDate,
  onNavigate,
  onSelectSlot,
  onSelectReservation,
  isSlotBlocked,
  rooms,
}: WeeklyTimetableProps) {
  const isSplitByRoom = Boolean(rooms && rooms.length > 1);
  const toRoomId = (resourceId: unknown) =>
    resourceId === undefined || resourceId === null ? undefined : String(resourceId);

  return (
    <div className="rbc-wrapper" aria-label="주간 타임테이블">
      <Calendar
        className={`weekly-calendar${isSplitByRoom ? ' split-by-room' : ''}`}
        localizer={localizer}
        events={reservations}
        date={currentDate}
        onNavigate={onNavigate}
        startAccessor="start"
        endAccessor="end"
        defaultView={Views.WORK_WEEK}
        views={[Views.WORK_WEEK]}
        toolbar={false}
        dayLayoutAlgorithm="no-overlap"
        selectable
        step={30}
        timeslots={2}
        min={new Date(1970, 1, 1, 9, 0, 0)}
        max={new Date(1970, 1, 1, 18, 0, 0)}
        style={{ height: 750 }}
        components={{
          event: isSplitByRoom ? CompactEventCard : WeeklyEventCard,
        }}
        {...(isSplitByRoom
          ? {
              resources: rooms,
              resourceIdAccessor: (room: TimetableRoom) => room.id,
              resourceTitleAccessor: (room: TimetableRoom) => room.name,
              resourceAccessor: (event: TimetableReservation) => event.roomId,
              resourceGroupingLayout: true,
            }
          : {})}
        eventPropGetter={(event) => getReservationEventStyle(event as TimetableReservation)}
        formats={{
          dayFormat: (date) => format(date, 'M/d (EEE)', { locale: ko }),
          eventTimeRangeFormat: () => '',
          timeGutterFormat: (date) => format(date, 'HH:mm'),
          selectRangeFormat: ({ start, end }) =>
            `${format(start, 'HH:mm')} – ${format(end, 'HH:mm')}`,
        }}
        messages={{
          work_week: 'WEEKLY',
          today: '오늘',
          previous: '‹',
          next: '›',
          noEventsInRange: '예약이 없습니다.',
        }}
        onSelectSlot={(slotInfo: SlotInfo) =>
          onSelectSlot(slotInfo.start, slotInfo.end, toRoomId(slotInfo.resourceId))
        }
        onSelecting={(slotInfo: { start: Date; end: Date; resourceId?: unknown }) => {
          if (!isSlotBlocked) return true;
          return !isSlotBlocked(slotInfo.start, slotInfo.end, toRoomId(slotInfo.resourceId));
        }}
        onSelectEvent={(event) => onSelectReservation?.(event as TimetableReservation)}
      />
    </div>
  );
}

export default WeeklyTimetable;
