from datetime import datetime
from zoneinfo import ZoneInfo
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from .config import TOKEN_PATH, SCOPES


def get_calendar_service():
    creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    service = build("calendar", "v3", credentials=creds)
    return service


def add_event(calendar_id: str, summary: str, start_dt: datetime,
              end_dt: datetime, description: str = None, location: str = None):
    """Create a new event in a specific calendar."""
    service = get_calendar_service()

    event = {
        "summary": summary,
        "description": description,
        "location": location,
        "start": {"dateTime": start_dt.isoformat(), "timeZone": "Europe/Zurich"},
        "end": {"dateTime": end_dt.isoformat(), "timeZone": "Europe/Zurich"},
    }

    created = service.events().insert(calendarId=calendar_id, body=event).execute()
    return created

def delete_event(calendar_id: str, event_id: str):
    service = get_calendar_service()
    try:
        service.events().delete(
            calendarId=calendar_id,
            eventId=event_id
        ).execute()
        return True

    except Exception as e:
        return False

def get_upcoming_events(calendar_id: str, n: int = 10):
    service = get_calendar_service()

    now = datetime.now(ZoneInfo("Europe/Zurich"))
   
    result = service.events().list(
        calendarId=calendar_id,
        timeMin=now.isoformat(),
        maxResults=n,
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    events = result.get("items", [])
    fc_events = []

    for e in events:
        start_raw = e["start"].get("dateTime") or e["start"].get("date")
        end_raw = e["end"].get("dateTime") or e["end"].get("date") or start_raw
        
        dt_start = datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
        dt_start_formatted = dt_start.strftime("%a %d %b %Y")

        dt_end = datetime.fromisoformat(end_raw.replace("Z", "+00:00"))
        dt_end_formatted = dt_end.strftime("%a %d %b %Y")

        if "T" in start_raw:

            start_formatted = dt_start.strftime("%H:%M")
        else:

            start_formatted = "All day"
        if "T" in end_raw:

            end_formatted = dt_end.strftime("%H:%M")
        else:
            end_formatted = start_formatted
       
        fc_events.append({
            "id": e["id"],
            "title": e.get("summary", "No title"),
            "start": start_raw,
            "end": end_raw,
            "date_start_formatted": dt_start_formatted,
            "date_end_formatted": dt_end_formatted,
            "start_formatted": start_formatted,
            "end_formatted": end_formatted,
            "description": e.get("description", "")
        })

    return fc_events

