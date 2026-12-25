import os
import sqlite3
import folium
from flask import Flask, redirect, render_template, request, session, url_for
from geopy.distance import geodesic
import pandas as pd
from werkzeug.security import check_password_hash, generate_password_hash

# =========================================================================
# BLOCK 1: APPLICATION SETUP & FLASK INITIALIZATION
# PRESENTATION NOTE: Here we initialize our Flask web application frame.
# We also configure a cryptographically secure random secret key. This is 
# critical for keeping user sessions tamper-proof and maintaining login states.
# =========================================================================
app = Flask(__name__)
app.secret_key = (
    os.urandom(24)  # Generates a secure random key for session management
)

# Get the directory where this script is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# =========================================================================
# BLOCK 2: PERFORMANCE OPTIMIZATION (GLOBAL DATA CACHING POOL)
# PRESENTATION NOTE: Instead of punishing our server's storage disk by reading the 
# ATM dataset CSV file over and over on every page refresh, we load it into RAM memory 
# once at startup using Pandas. This acts as an optimized global cache wrapper.
# =========================================================================
ATM_DATA_CACHE = pd.read_csv(os.path.join(BASE_DIR, "atm_data.csv"))


# =========================================================================
# BLOCK 3: LOCAL ARCHITECTURE STORAGE (SQLITE INITIALIZATION)
# PRESENTATION NOTE: We initialize a lightweight SQLite relational database engine.
# If the database file or 'users' table doesn't exist yet, this block safely creates it, 
# setting up unique constraints for usernames and emails to prevent duplicate accounts.
# =========================================================================
def init_db():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT UNIQUE,
            password TEXT
        )
    """)
    conn.commit()
    conn.close()


init_db()


# =========================================================================
# BLOCK 4: THE HOME ROUTE TRAFFIC CONTROLLER
# PRESENTATION NOTE: This route acts as our application's initial gatekeeper. 
# If a user tries to visit the root URL, we check their active session state. 
# If they are already logged in, they bypass login and go straight to the dashboard; 
# otherwise, they're seamlessly redirected to the login interface.
# =========================================================================
@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# =========================================================================
# BLOCK 5: SECURE USER SIGNUP ENGINE
# PRESENTATION NOTE: This block processes new account registrations. 
# Crucially, we NEVER store raw passwords. We employ a robust, industry-standard 
# PBKDF2 hashing algorithm via Werkzeug to securely salt and hash user passwords 
# before sending them to the database. If an email is already taken, an IntegrityError is caught.
# =========================================================================
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]

        # Secure password processing with PBKDF2 hashing algorithm
        hashed_password = generate_password_hash(password)

        try:
            conn = sqlite3.connect("users.db")
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (username, email, hashed_password),
            )
            conn.commit()
            conn.close()
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            return "Email address already registered!"

    return render_template("signup.html")


# =========================================================================
# BLOCK 6: SECURE AUTHENTICATION CHECKPOINT
# PRESENTATION NOTE: The login system queries our SQLite data asset based on user email.
# Instead of dangerously matching strings directly, we use the `check_password_hash` utility 
# to safely cross-examine the incoming submission against the stored cryptographic signature.
# Upon validation, session variables are provisioned to unlock the main application features.
# =========================================================================
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("users.db")
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, username, password FROM users WHERE email=?", (email,)
        )
        user = cursor.fetchone()
        conn.close()

        # Check hash signature safely against plain user submission
        if user and check_password_hash(user[2], password):
            session["user_id"] = user[0]
            session["username"] = user[1]
            return redirect(url_for("dashboard"))
        else:
            return "Invalid Credentials", 401

    return render_template("login.html")


# =========================================================================
# BLOCK 7: LOGOUT & SESSION TERMINATION
# PRESENTATION NOTE: This segment clears all session key-value pairs stored in cookies.
# Wiping the data wrapper effectively signs the user out, closing security loopholes,
# and reroutes them safely back to the login page.
# =========================================================================
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# =========================================================================
# BLOCK 8: CORE DASHBOARD ENGINE (GEOSPATIAL DISTANCE COMPUTATION)
# PRESENTATION NOTE: This is the brain of the app. It enforces a strict session gate.
# We explicitly anchor the user's default viewport position coordinates to the 
# NSIC Technical Service Center. We spin up a fresh copy of our cached dataframe 
# and perform an optimized, vectorized Lambda operation using Geopy's geodesic 
# formula to map the exact kilometer physical distance from the user to every single ATM asset.
# =========================================================================
@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    # Session Guard: Block unauthorized entries
    if "user_id" not in session:
        return redirect(url_for("login"))

    # NSIC Technical Service Center coordinates as the default user location
    user_location = (17.4783, 78.5656)

    # Work on a copy of the global dataframe to prevent mutability conflicts
    data = ATM_DATA_CACHE.copy()

    # Vectorized / Optimized calculation wrapper using a Lambda call
    data["distance_km"] = data.apply(
        lambda row: round(
            geodesic(user_location, (row["latitude"], row["longitude"])).km, 2
        ),
        axis=1,
    )

    # Base filtering configuration (Within 10 KM radius)
    default_filtered = data[data["distance_km"] <= 10].copy()

    # Initialize dynamic verification variables
    amount = 0
    bank = ""

    # =========================================================================
    # BLOCK 9: DYNAMIC CASH FILTRATION & STATUS EVALUATION LOGIC
    # PRESENTATION NOTE: Here we manage active POST filter submissions. 
    # CRITICAL INNOVATION IN OUR SOLUTION: Instead of completely purging dry or out-of-cash 
    # ATMs from our system loop entirely, we assess them with a conditional boolean status flag 
    # ('has_enough_cash'). This keeps depleted ATMs accessible within the dataset pipeline loop 
    # so Folium can render them as descriptive RED markers on our frontend map interface.
    # =========================================================================
    if request.method == "POST":
        bank = request.form.get("bank", "").strip()
        amount_str = request.form.get("amount", "0")
        amount = int(amount_str) if amount_str.isdigit() else 0

        filtered = default_filtered.copy()

        # Filter by Bank name if specific criteria is provided
        if bank:
            filtered = filtered[filtered["bank"].str.upper() == bank.upper()]

        # CRITICAL CHANGE: Instead of dropping rows that lack cash, we evaluate them with a status flag.
        # This keeps the dry ATMs in the dataset loop so Folium can render them as RED markers.
        filtered["has_enough_cash"] = filtered["cash_available"] >= amount
        tables = filtered.to_dict(orient="records")
    else:
        # Default state (Pre-filter): All ATMs with money > 0 are available
        default_filtered["has_enough_cash"] = (
            default_filtered["cash_available"] > 0
        )
        tables = default_filtered.to_dict(orient="records")

    # =========================================================================
    # BLOCK 10: INTERACTIVE GEOSPATIAL MAP BUILDING (FOLIUM INITIALIZATION)
    # PRESENTATION NOTE: Here we construct our interactive map canvas centered on our user location.
    # We overlay a distinct blue pin representing the user profile's pinpoint position, 
    # and overlay a translucent 10-kilometer blue radial boundary circle. This gives the audience 
    # clear visual situational awareness of our lookup threshold.
    # =========================================================================
    atm_map = folium.Map(location=user_location, zoom_start=13)

    # Core User Pinpoint
    folium.Marker(
        user_location,
        popup="🏢 NSIC Technical Service Center (You Are Here)",
        tooltip="Your Location",
        icon=folium.Icon(color="blue", icon="user", prefix="fa"),
    ).add_to(atm_map)

    # Boundary Radius Representation
    folium.Circle(
        user_location,
        radius=10000,
        color="#3b82f6",
        fill=True,
        fill_color="#3b82f6",
        fill_opacity=0.05,
        weight=1,
    ).add_to(atm_map)

    # =========================================================================
    # BLOCK 11: VISUAL MARKER CONTEXT RENDERING LOOP
    # PRESENTATION NOTE: This processing section iterates through our filtered table records.
    # We dynamically switch asset color profiles based on our conditional 'has_enough_cash' flag:
    # A vibrant GREEN 'money-bill' marker shows success, while a structural RED 'ban' marker 
    # immediately alerts users to cash shortfalls inside the descriptive HTML popup layouts.
    # =========================================================================
    for atm in tables:
        popup_text = f"""
        <div style="font-family: 'Poppins', sans-serif; font-size:12px; width:180px;">
            <b>{atm['bank']} ATM</b><br>
            📍 {atm['location']}<br>
            💰 Cash: ₹{atm['cash_available']:,}<br>
            📏 Distance: {atm['distance_km']} km<br>
            ⚡ Status: {"<b style='color:green;'>AVAILABLE</b>" if atm['has_enough_cash'] else "<b style='color:red;'>UNAVAILABLE</b>"}
        </div>
        """
        
        # CRITICAL LOGIC FIX: Make sure green matches True and red matches False
        if atm['has_enough_cash']:
            marker_color = 'green'
            marker_icon = 'money-bill'
        else:
            marker_color = 'red'
            marker_icon = 'ban'

        folium.Marker(
            [atm['latitude'], atm['longitude']],
            popup=folium.Popup(popup_text, max_width=250),
            tooltip=f"{atm['bank']} ATM",
            icon=folium.Icon(color=marker_color, prefix='fa', icon=marker_icon)
        ).add_to(atm_map)
        
        # Determine the contextual labels for the UI Map popup window
        status_text = (
            "<b style='color:green;'>AVAILABLE</b>"
            if atm["has_enough_cash"]
            else "<b style='color:red;'>UNAVAILABLE (INSUFFICIENT CASH)</b>"
        )

        popup_text = f"""
        <div style="font-family: 'Poppins', sans-serif; font-size:12px; width:180px;">
            <b>{atm['bank']} ATM</b><br>
            📍 {atm['location']}<br>
            💰 Cash: ₹{atm['cash_available']:,}<br>
            📏 Distance: {atm['distance_km']} km<br>
            ⚡ Status: {status_text}
        </div>
        """

        # Update visual markers based on the validation status flag evaluation
        marker_color = "green" if atm["has_enough_cash"] else "red"
        marker_icon = "money-bill" if atm["has_enough_cash"] else "ban"

        folium.Marker(
            [atm["latitude"], atm["longitude"]],
            popup=folium.Popup(popup_text, max_width=250),
            tooltip=f"{atm['bank']} ATM",
            icon=folium.Icon(
                color=marker_color, prefix="fa", icon=marker_icon
            ),
        ).add_to(atm_map)

    # =========================================================================
    # BLOCK 12: MULTI-USER ISOLATION STORAGE & TEMPLATE COMPILATION
    # PRESENTATION NOTE: To ensure different logged-in accounts don't cause processing 
    # collisions or map leakage on a shared local host, we append each user's unique ID 
    # token to the generated static HTML map filename. Finally, we pass the compiled map, 
    # clean table dictionary records, and user session profiles directly to dashboard.html.
    # =========================================================================
    map_file = f"atm_map_{session['user_id']}.html"
    static_dir = os.path.join(BASE_DIR, "static")

    if not os.path.exists(static_dir):
        os.makedirs(static_dir)

    atm_map.save(os.path.join(static_dir, map_file))

    return render_template(
        "dashboard.html",
        tables=tables,
        map_file=map_file,
        username=session.get("username", "User"),
    )


# =========================================================================
# BLOCK 13: APPLICATION DESKTOP RUNNER
# PRESENTATION NOTE: This is our main application execution entry checkpoint. 
# It fires up our web deployment engine locally on our machine with live hot-reloading 
# Debug mode activated for frictionless, immediate feedback during development testing.
# =========================================================================
if __name__ == "__main__":
    app.run(debug=True)