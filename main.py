from fastapi import FastAPI, Header, HTTPException ,  Request
from flask import request
from pydantic import BaseModel
from typing import Optional
from auth import router, tokens
from database import SessionLocal
from sqlalchemy import text
from typing import Optional
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import pyodbc

app = FastAPI()

app.mount("/static", StaticFiles(directory="frontend/static"), name="static")


templates = Jinja2Templates(directory="frontend/templates")
conn = pyodbc.connect(
    "DRIVER={SQL Server};"
    "SERVER=DESKTOP-7FDFEIV;"
    "DATABASE=TicketBookingDB;"
    "Trusted_Connection=yes;"
)

cursor = conn.cursor()

cursor.execute("SELECT * FROM dbo.Events")

for row in cursor:
    print(row)

conn.close()

@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"request": request}
    )

@app.get("/signup")
def signup(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="signup.html",
        context={"request": request}
    )

@app.get("/login")
def login(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"request": request}
    )
app.include_router(router)


class BookingRequest(BaseModel):
    tickets_count: int
    seats: Optional[list[str]] = []

@app.post("/book/{event_id}")
def book_ticket(event_id: int, request: BookingRequest, token: str = Header(None)):
    if token not in tokens:
        return {"error": "You must login first"}

    user_email = tokens[token]
    db = SessionLocal()

    try:
        event = db.execute(text("SELECT * FROM Events WHERE id = :id"), {"id": event_id}).fetchone()
        user = db.execute(text("SELECT id FROM Users WHERE email = :email"), {"email": user_email}).fetchone()

        if not event:
            return {"error": "Event not found ❌"}

        total_amount = event.price * request.tickets_count

        if event.total_seats > 0:
            if not request.seats or len(request.seats) != request.tickets_count:
                return {"error": f"This event requires choosing {request.tickets_count} specific seats 🪑"}

            # التأكد من توافر الكراسي
            for seat in request.seats:
                ticket = db.execute(text("""
                    SELECT id FROM Tickets WHERE event_id = :event_id 
                    AND seat_number = :seat AND status = 'available'
                """), {"event_id": event_id, "seat": seat}).fetchone()

                if not ticket:
                    return {"error": f"Seat {seat} is not available ❌"}

        else:
            booked_so_far = db.execute(text("""
                SELECT SUM(tickets_count) FROM Bookings WHERE event_id = :id
            """), {"id": event_id}).scalar() or 0


            if booked_so_far + request.tickets_count > event.tickets_count:
                return {"error": f"Sold out! Only {event.tickets_count - booked_so_far} tickets left."}


        db.execute(text("""
            INSERT INTO Bookings (customer_email, customer_id, event_id, booking_date, total_amount, status, tickets_count)
            VALUES (:email, :c_id, :event_id, GETDATE(), :total, 'Confirmed', :t_count)
        """), {
            "email": user_email,
            "c_id": user.id,
            "event_id": event_id,
            "total": total_amount,
            "t_count": request.tickets_count
        })
        db.commit()

        booking_id = db.execute(text("SELECT TOP 1 id FROM Bookings ORDER BY id DESC")).fetchone().id


        if event.total_seats > 0:
            for seat in request.seats:
                ticket = db.execute(text("SELECT id FROM Tickets WHERE event_id = :e_id AND seat_number = :s"), 
                                    {"e_id": event_id, "s": seat}).fetchone()
                
                db.execute(text("UPDATE Tickets SET status = 'booked' WHERE id = :id"), {"id": ticket.id})
                
                db.execute(text("INSERT INTO Booking_Ticket (booking_id, ticket_id) VALUES (:b_id, :t_id)"), 
                           {"b_id": booking_id, "t_id": ticket.id})
            db.commit()

        return {
            "message": "Booked Successfully ✅",
            "booking_id": booking_id,
            "total_amount": total_amount,
            "type": "Seat-based" if event.total_seats > 0 else "General Admission"
        }

    finally:
        db.close()

@app.get("/events")
def get_events(
    request: Request,
    name: Optional[str] = None,
    location: Optional[str] = None,
    date: Optional[str] = None,
    category: Optional[str] = None
):
    db = SessionLocal()
    result = db.execute(text("SELECT id, name, date, time, location, category, price, total_seats, tickets_count FROM Events")).fetchall()
    db.close()

    events = []
    for row in result:
        event_data = {
            "id": row.id,
            "name": row.name,
            "date": str(row.date),
            "time": str(row.time),
            "location": row.location,
            "category": row.category,
            "price": row.price,
            "total_seats": row.total_seats,
            "capacity_limit": row.tickets_count
        }

        if name and name.lower() not in event_data["name"].lower():
            continue
        if location and location.lower() not in event_data["location"].lower():
            continue
        if category and category.lower() != event_data["category"].lower():
            continue
        if date and date != event_data["date"]:
            continue

        events.append(event_data)

    return templates.TemplateResponse(
        request=request,
        name="events.html",
        context={"request": request, "events": events}
    )

@app.get("/events/{event_id}/tickets")
def get_tickets(event_id: int):
    db = SessionLocal()
    result = db.execute(text("""
        SELECT seat_number FROM Tickets
        WHERE event_id = :event_id AND status = 'available'
    """), {"event_id": event_id}).fetchall()
    
    seats = [row.seat_number for row in result]
    db.close()
    return {"event_id": event_id, "available_seats": seats}


@app.get("/event/{event_id}")
def get_event_detail(event_id: int, request: Request):
    db = SessionLocal()

    event = db.execute(
        text("SELECT * FROM Events WHERE id = :id"),
        {"id": event_id}
    ).fetchone()

    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    seats = []
    if event.total_seats > 0:
        result = db.execute(text("""
            SELECT seat_number FROM Tickets
            WHERE event_id = :event_id AND status = 'available'
        """), {"event_id": event_id}).fetchall()
        seats = [row.seat_number for row in result]

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="eventDetail.html",
        context={"request": request, "event": event, "seats": seats}
    )

@app.get("/bookings")
def get_bookings():
    db = SessionLocal()
    result = db.execute(text("SELECT id, customer_email, customer_id, event_id, tickets_count, total_amount, status FROM Bookings")).fetchall()
    
    bookings = []
    for row in result:
        bookings.append({
            "booking_id": row.id,
            "customer_email": row.customer_email,
            "customer_id": row.customer_id,
            "event_id": row.event_id,
            "tickets_count": row.tickets_count,
            "total_amount": row.total_amount,
            "status": row.status
        })
    db.close()
    return bookings

@app.get("/event/{event_id}/book")
def book_page(event_id: int, request: Request):
    db = SessionLocal()
    
    event = db.execute(
        text("SELECT * FROM Events WHERE id = :id"),
        {"id": event_id}
    ).fetchone()
    
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    seats = []
    if event.total_seats > 0:
        result = db.execute(text("""
            SELECT seat_number FROM Tickets
            WHERE event_id = :event_id AND status = 'available'
        """), {"event_id": event_id}).fetchall()
        seats = [row.seat_number for row in result]

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="booking.html",
        context={"request": request, "event": event, "seats": seats}
    )