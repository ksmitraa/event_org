# Event Organization System

A web-based event management application built with Flask, allowing users to register, book events, and administrators to manage events and bookings.

## Features

### User Features
- User registration and login
- Browse available events
- Book events with payment processing
- View personal bookings
- Secure password hashing

### Admin Features
- Admin registration and login
- Create, edit, and delete events
- View all bookings
- Manage event details (name, description, date, price, capacity)

## Technologies Used

- **Backend**: Flask (Python)
- **Database**: MySQL
- **Frontend**: HTML, CSS
- **Security**: Werkzeug for password hashing
- **Other**: UUID for unique identifiers, datetime for date validation

## Installation

1. **Clone the repository**:
   ```bash
   git clone <repository-url>
   cd event_org
   ```

2. **Install dependencies**:
   ```bash
   pip install flask mysql-connector-python werkzeug
   ```

3. **Set up the database**:
   - Install MySQL
   - Create a database named `event_system`
   - Run the SQL script in `database.sql` to create tables

4. **Configure database connection**:
   Update the `get_db()` function in `app.py` with your MySQL credentials:
   ```python
   return mysql.connector.connect(
       host="localhost",
       user="your_username",
       password="your_password",
       database="event_system"
   )
   ```

5. **Run the application**:
   ```bash
   python app.py
   ```
   The app will run on `http://localhost:5000`

## Database Schema

The application uses the following tables:
- `users`: User information
- `admins`: Admin information
- `events`: Event details
- `bookings`: Booking records

## Usage

1. **User Registration**: Visit `/register` to create a new user account
2. **User Login**: Visit `/user_login` to log in as a user
3. **Admin Registration**: Visit `/admin_register` to create an admin account
4. **Admin Login**: Visit `/admin_login` to log in as an admin
5. **Event Management**: Admins can add/edit events via the dashboard
6. **Booking**: Users can browse and book events

## Security Notes

- Passwords are hashed using Werkzeug's security functions
- Sessions are used for user authentication
- Input validation is implemented for dates and forms

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## License

This project is open-source. Feel free to use and modify as needed.