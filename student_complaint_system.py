"""
Student Complaint Management System
A desktop application for managing student complaints with staff resolution tracking
"""

import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from datetime import datetime
import hashlib
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


class Database:
    """Database handler for the complaint management system"""
    
    def __init__(self, db_name="complaints.db"):
        self.db_name = db_name
        self.init_database()
    
    def get_connection(self):
        """Create and return a database connection"""
        return sqlite3.connect(self.db_name)
    
    def init_database(self):
        """Initialize database tables"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Users table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('student', 'staff')),
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                email TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Complaints table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT DEFAULT 'Pending' CHECK(status IN ('Pending', 'In Progress', 'Resolved')),
                student_id INTEGER NOT NULL,
                staff_response TEXT,
                date_created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                date_resolved TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES users(id)
            )
        ''')
        
        conn.commit()
        
        # Create default staff account if not exists
        cursor.execute("SELECT * FROM users WHERE username = 'admin'")
        if not cursor.fetchone():
            hashed_pw = self.hash_password("admin123")
            cursor.execute('''
                INSERT INTO users (name, role, username, password, email)
                VALUES (?, ?, ?, ?, ?)
            ''', ("Admin User", "staff", "admin", hashed_pw, "admin@school.edu"))
            conn.commit()
        
        conn.close()
    
    def hash_password(self, password):
        """Hash password using SHA-256"""
        return hashlib.sha256(password.encode()).hexdigest()
    
    def register_user(self, name, role, username, password, email=""):
        """Register a new user"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            hashed_pw = self.hash_password(password)
            cursor.execute('''
                INSERT INTO users (name, role, username, password, email)
                VALUES (?, ?, ?, ?, ?)
            ''', (name, role, username, hashed_pw, email))
            conn.commit()
            conn.close()
            return True, "Registration successful!"
        except sqlite3.IntegrityError:
            return False, "Username already exists!"
        except Exception as e:
            return False, f"Error: {str(e)}"
    
    def authenticate_user(self, username, password):
        """Authenticate user credentials"""
        conn = self.get_connection()
        cursor = conn.cursor()
        hashed_pw = self.hash_password(password)
        cursor.execute('''
            SELECT id, name, role, email FROM users 
            WHERE username = ? AND password = ?
        ''', (username, hashed_pw))
        user = cursor.fetchone()
        conn.close()
        return user
    
    def add_complaint(self, title, category, description, student_id):
        """Add a new complaint"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO complaints (title, category, description, student_id)
                VALUES (?, ?, ?, ?)
            ''', (title, category, description, student_id))
            conn.commit()
            conn.close()
            return True, "Complaint submitted successfully!"
        except Exception as e:
            return False, f"Error: {str(e)}"
    
    def get_student_complaints(self, student_id):
        """Get all complaints for a specific student"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, title, category, description, status, staff_response, 
                   date_created, date_resolved
            FROM complaints
            WHERE student_id = ?
            ORDER BY date_created DESC
        ''', (student_id,))
        complaints = cursor.fetchall()
        conn.close()
        return complaints
    
    def get_all_complaints(self, category_filter=None, status_filter=None):
        """Get all complaints with optional filters"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = '''
            SELECT c.id, c.title, c.category, c.description, c.status, 
                   c.staff_response, c.date_created, c.date_resolved,
                   u.name as student_name, u.email as student_email
            FROM complaints c
            JOIN users u ON c.student_id = u.id
            WHERE 1=1
        '''
        params = []
        
        if category_filter and category_filter != "All":
            query += " AND c.category = ?"
            params.append(category_filter)
        
        if status_filter and status_filter != "All":
            query += " AND c.status = ?"
            params.append(status_filter)
        
        query += " ORDER BY c.date_created DESC"
        
        cursor.execute(query, params)
        complaints = cursor.fetchall()
        conn.close()
        return complaints
    
    def update_complaint(self, complaint_id, status, staff_response):
        """Update complaint status and response"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            date_resolved = None
            if status == "Resolved":
                date_resolved = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cursor.execute('''
                UPDATE complaints
                SET status = ?, staff_response = ?, date_resolved = ?
                WHERE id = ?
            ''', (status, staff_response, date_resolved, complaint_id))
            
            conn.commit()
            conn.close()
            return True, "Complaint updated successfully!"
        except Exception as e:
            return False, f"Error: {str(e)}"
    
    def delete_complaint(self, complaint_id):
        """Delete a complaint"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM complaints WHERE id = ?", (complaint_id,))
            conn.commit()
            conn.close()
            return True, "Complaint deleted successfully!"
        except Exception as e:
            return False, f"Error: {str(e)}"
    
    def get_complaint_by_id(self, complaint_id):
        """Get specific complaint details"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT c.*, u.name as student_name, u.email as student_email
            FROM complaints c
            JOIN users u ON c.student_id = u.id
            WHERE c.id = ?
        ''', (complaint_id,))
        complaint = cursor.fetchone()
        conn.close()
        return complaint


class EmailNotifier:
    """Email notification handler"""
    
    def __init__(self):
        self.enabled = False
        self.smtp_server = ""
        self.smtp_port = 587
        self.sender_email = ""
        self.sender_password = ""
    
    def configure(self, smtp_server, smtp_port, sender_email, sender_password):
        """Configure email settings"""
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.sender_email = sender_email
        self.sender_password = sender_password
        self.enabled = True
    
    def send_notification(self, recipient_email, subject, message):
        """Send email notification"""
        if not self.enabled or not recipient_email:
            return False
        
        try:
            msg = MIMEMultipart()
            msg['From'] = self.sender_email
            msg['To'] = recipient_email
            msg['Subject'] = subject
            
            msg.attach(MIMEText(message, 'plain'))
            
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.sender_email, self.sender_password)
            server.send_message(msg)
            server.quit()
            return True
        except Exception as e:
            print(f"Email error: {str(e)}")
            return False


class ComplaintManagementApp:
    """Main application class"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("Student Complaint Management System")
        self.root.geometry("1200x700")
        self.root.resizable(True, True)
        
        # Set minimum window size
        self.root.minsize(1000, 600)
        
        # Make window responsive
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        
        # Initialize database and email notifier
        self.db = Database()
        self.email_notifier = EmailNotifier()
        
        # User session
        self.current_user = None
        
        # Modern color scheme
        self.colors = {
            'primary': '#2C3E50',      # Lighter navy for header
            'secondary': '#0F4C75',    # Deep blue
            'accent': '#3282B8',       # Bright blue
            'success': '#1E9B6F',      # Darker teal green (between #00D9A3 and #27AE60)
            'warning': '#FF6B35',      # Orange
            'danger': '#DC3545',       # Red
            'light': '#E8ECEF',        # Darker light gray background
            'lighter': '#FFFFFF',      # White
            'dark': '#212529',         # Dark gray
            'text': '#1A1A1A',         # Darker text for better readability
            'border': '#CED4DA'        # Slightly darker border
        }
        
        # Status colors
        self.status_colors = {
            'Pending': '#DC3545',
            'In Progress': '#FF6B35',
            'Resolved': '#1E9B6F'
        }
        
        # Configure styles
        self.setup_styles()
        
        # Show login screen
        self.show_login_screen()
    
    def setup_styles(self):
        """Setup ttk styles"""
        style = ttk.Style()
        style.theme_use('clam')
        
        # Configure Treeview
        style.configure("Treeview",
                       background="white",
                       foreground=self.colors['text'],
                       rowheight=35,
                       fieldbackground="white",
                       borderwidth=0,
                       font=('Segoe UI', 10))
        
        style.map('Treeview',
                 background=[('selected', self.colors['accent'])],
                 foreground=[('selected', 'white')])
        
        style.configure("Treeview.Heading",
                       background=self.colors['secondary'],
                       foreground='white',
                       relief='flat',
                       font=('Segoe UI', 10, 'bold'))
        
        style.map("Treeview.Heading",
                 background=[('active', self.colors['accent'])])
        
        # Button styles - Modern flat design with hover effects
        style.configure('Primary.TButton', 
                       background=self.colors['accent'],
                       foreground='white',
                       borderwidth=0,
                       focuscolor='none',
                       padding=12,
                       font=('Segoe UI', 10, 'bold'))
        
        style.map('Primary.TButton',
                 background=[('active', self.colors['secondary']),
                           ('pressed', self.colors['secondary'])])
        
        style.configure('Success.TButton',
                       background=self.colors['success'],
                       foreground='white',
                       borderwidth=0,
                       focuscolor='none',
                       padding=12,
                       font=('Segoe UI', 10, 'bold'))
        
        style.map('Success.TButton',
                 background=[('active', '#00C794'),
                           ('pressed', '#00C794')])
        
        style.configure('Danger.TButton',
                       background=self.colors['danger'],
                       foreground='white',
                       borderwidth=0,
                       focuscolor='none',
                       padding=10,
                       font=('Segoe UI', 9, 'bold'))
        
        style.map('Danger.TButton',
                 background=[('active', '#E63946'),
                           ('pressed', '#E63946')])
        
        # Label styles - all black text
        style.configure('Title.TLabel',
                       font=('Segoe UI', 24, 'bold'),
                       foreground=self.colors['text'],
                       background=self.colors['light'])
        
        style.configure('Header.TLabel',
                       font=('Segoe UI', 16, 'bold'),
                       foreground=self.colors['text'],
                       background=self.colors['light'])
        
        style.configure('Subheader.TLabel',
                       font=('Segoe UI', 12),
                       foreground=self.colors['text'],
                       background=self.colors['light'])
        
        # Default label style
        style.configure('TLabel',
                       foreground=self.colors['text'],
                       background='white',
                       font=('Segoe UI', 10))
        
        # Entry field style - Modern with border
        style.configure('TEntry',
                       foreground=self.colors['text'],
                       fieldbackground='white',
                       borderwidth=1,
                       relief='solid',
                       font=('Segoe UI', 10))
        
        # Combobox style
        style.configure('TCombobox',
                       foreground=self.colors['text'],
                       fieldbackground='white',
                       background='white',
                       borderwidth=1,
                       arrowsize=15,
                       font=('Segoe UI', 10))
        
        # Notebook (tabs) style - remove borders
        style.configure('TNotebook',
                       background=self.colors['light'],
                       borderwidth=0)
        
        style.configure('TNotebook.Tab',
                       background='white',
                       foreground=self.colors['text'],
                       padding=[20, 10],
                       borderwidth=0,
                       font=('Segoe UI', 11, 'bold'))
        
        style.map('TNotebook.Tab',
                 background=[('selected', self.colors['accent'])],
                 foreground=[('selected', 'white')],
                 expand=[('selected', [1, 1, 1, 0])])
    
    def clear_window(self):
        """Clear all widgets from the window"""
        for widget in self.root.winfo_children():
            widget.destroy()
    
    def show_login_screen(self):
        """Display login screen"""
        self.clear_window()
        
        # Main frame with gradient effect (using solid color)
        main_frame = tk.Frame(self.root, bg=self.colors['light'])
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Login container with shadow effect
        login_container = tk.Frame(main_frame, bg=self.colors['lighter'])
        login_container.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        
        # Add padding frame for shadow effect
        login_frame = tk.Frame(login_container, bg='white', padx=50, pady=40,
                              relief=tk.FLAT, bd=2, highlightbackground=self.colors['border'],
                              highlightthickness=1)
        login_frame.pack(padx=2, pady=2)
        
        # Logo/Icon area (using text as icon)
        icon_frame = tk.Frame(login_frame, bg='white')
        icon_frame.grid(row=0, column=0, columnspan=2, pady=(0, 10))
        
        icon_label = tk.Label(icon_frame, text="📋", font=('Segoe UI', 48), bg='white')
        icon_label.pack()
        
        # Title
        title_label = ttk.Label(login_frame, text="Student Complaint System",
                               style='Title.TLabel')
        title_label.grid(row=1, column=0, columnspan=2, pady=(0, 10))
        
        subtitle_label = ttk.Label(login_frame, text="Manage complaints efficiently",
                                   style='Subheader.TLabel')
        subtitle_label.grid(row=2, column=0, columnspan=2, pady=(0, 30))
        
        # Username with icon
        username_frame = tk.Frame(login_frame, bg='white')
        username_frame.grid(row=3, column=0, columnspan=2, sticky=tk.W, pady=10)
        
        ttk.Label(username_frame, text="👤 Username", font=('Segoe UI', 10)).pack(anchor=tk.W)
        username_entry = ttk.Entry(username_frame, font=('Segoe UI', 11), width=30)
        username_entry.pack(fill=tk.X, pady=(5, 0), ipady=8)
        
        # Password with icon
        password_frame = tk.Frame(login_frame, bg='white')
        password_frame.grid(row=4, column=0, columnspan=2, sticky=tk.W, pady=10)
        
        ttk.Label(password_frame, text="🔒 Password", font=('Segoe UI', 10)).pack(anchor=tk.W)
        password_entry = ttk.Entry(password_frame, font=('Segoe UI', 11), width=30, show='●')
        password_entry.pack(fill=tk.X, pady=(5, 0), ipady=8)
        
        # Login button
        def login():
            username = username_entry.get().strip()
            password = password_entry.get().strip()
            
            if not username or not password:
                messagebox.showerror("Error", "Please enter both username and password!")
                return
            
            user = self.db.authenticate_user(username, password)
            if user:
                self.current_user = {
                    'id': user[0],
                    'name': user[1],
                    'role': user[2],
                    'email': user[3]
                }
                
                if user[2] == 'student':
                    self.show_student_dashboard()
                else:
                    self.show_staff_dashboard()
            else:
                messagebox.showerror("Error", "Invalid username or password!")
        
        login_btn_frame = tk.Frame(login_frame, bg='white')
        login_btn_frame.grid(row=5, column=0, columnspan=2, pady=25)
        
        login_btn = ttk.Button(login_btn_frame, text="Sign In", 
                              style='Primary.TButton', command=login, width=30)
        login_btn.pack()
        
        # Register link with better styling
        register_frame = tk.Frame(login_frame, bg='white')
        register_frame.grid(row=6, column=0, columnspan=2, pady=(10, 0))
        
        tk.Label(register_frame, text="Don't have an account?", 
                bg='white', fg=self.colors['text'], font=('Segoe UI', 9)).pack(side=tk.LEFT)
        
        register_link = tk.Label(register_frame, text="Register here",
                                bg='white', fg=self.colors['accent'],
                                font=('Segoe UI', 9, 'bold', 'underline'),
                                cursor='hand2')
        register_link.pack(side=tk.LEFT, padx=5)
        register_link.bind('<Button-1>', lambda e: self.show_register_screen())
        
        # Add hover effect
        register_link.bind('<Enter>', lambda e: register_link.config(fg=self.colors['secondary']))
        register_link.bind('<Leave>', lambda e: register_link.config(fg=self.colors['accent']))
        
        # Bind Enter key
        password_entry.bind('<Return>', lambda e: login())
        username_entry.bind('<Return>', lambda e: password_entry.focus())
    
    def show_register_screen(self):
        """Display registration screen"""
        self.clear_window()
        
        # Split screen container
        container = tk.Frame(self.root, bg='white')
        container.pack(fill=tk.BOTH, expand=True)
        
        # Left side - modern branding
        left_panel = tk.Frame(container, bg=self.colors['primary'], width=450)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH)
        left_panel.pack_propagate(False)
        
        branding = tk.Frame(left_panel, bg=self.colors['primary'])
        branding.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        
        tk.Label(branding, text="📝", font=('Segoe UI', 80),
                bg=self.colors['primary']).pack(pady=(0, 20))
        
        tk.Label(branding, text="Create Account", 
                font=('Segoe UI', 28, 'bold'),
                bg=self.colors['primary'], fg='white').pack(pady=(0, 10))
        
        tk.Label(branding, text="Join our complaint management system",
                font=('Segoe UI', 12),
                bg=self.colors['primary'], fg='#D0D0D0').pack()
        
        # Right side - registration form
        right_panel = tk.Frame(container, bg='white')
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        form_container = tk.Frame(right_panel, bg='white')
        form_container.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        
        # Title
        tk.Label(form_container, text="Sign Up", 
                font=('Segoe UI', 24, 'bold'),
                bg='white', fg=self.colors['text']).pack(pady=(0, 30))
        
        # Form fields with icons
        name_frame = tk.Frame(form_container, bg='white')
        name_frame.pack(fill=tk.X, pady=8)
        tk.Label(name_frame, text="Full Name", font=('Segoe UI', 10, 'bold'),
                bg='white', fg=self.colors['text']).pack(anchor=tk.W, pady=(0, 5))
        name_container = tk.Frame(name_frame, bg='white',
                                  highlightbackground=self.colors['border'],
                                  highlightthickness=1)
        name_container.pack(fill=tk.X)
        tk.Label(name_container, text="👤", font=('Segoe UI', 14),
                bg='white').pack(side=tk.LEFT, padx=(10, 5))
        name_entry = tk.Entry(name_container, font=('Segoe UI', 11),
                             relief=tk.FLAT, bd=0, fg=self.colors['text'], bg='white')
        name_entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 10), pady=10)
        
        # Email
        email_frame = tk.Frame(form_container, bg='white')
        email_frame.pack(fill=tk.X, pady=8)
        tk.Label(email_frame, text="Email", font=('Segoe UI', 10, 'bold'),
                bg='white', fg=self.colors['text']).pack(anchor=tk.W, pady=(0, 5))
        email_container = tk.Frame(email_frame, bg='white',
                                   highlightbackground=self.colors['border'],
                                   highlightthickness=1)
        email_container.pack(fill=tk.X)
        tk.Label(email_container, text="✉️", font=('Segoe UI', 14),
                bg='white').pack(side=tk.LEFT, padx=(10, 5))
        email_entry = tk.Entry(email_container, font=('Segoe UI', 11),
                              relief=tk.FLAT, bd=0, fg=self.colors['text'], bg='white')
        email_entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 10), pady=10)
        
        # Username
        username_frame = tk.Frame(form_container, bg='white')
        username_frame.pack(fill=tk.X, pady=8)
        tk.Label(username_frame, text="Username", font=('Segoe UI', 10, 'bold'),
                bg='white', fg=self.colors['text']).pack(anchor=tk.W, pady=(0, 5))
        username_container = tk.Frame(username_frame, bg='white',
                                      highlightbackground=self.colors['border'],
                                      highlightthickness=1)
        username_container.pack(fill=tk.X)
        tk.Label(username_container, text="🔑", font=('Segoe UI', 14),
                bg='white').pack(side=tk.LEFT, padx=(10, 5))
        username_entry = tk.Entry(username_container, font=('Segoe UI', 11),
                                 relief=tk.FLAT, bd=0, fg=self.colors['text'], bg='white')
        username_entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 10), pady=10)
        
        # Password
        password_frame = tk.Frame(form_container, bg='white')
        password_frame.pack(fill=tk.X, pady=8)
        tk.Label(password_frame, text="Password", font=('Segoe UI', 10, 'bold'),
                bg='white', fg=self.colors['text']).pack(anchor=tk.W, pady=(0, 5))
        password_container = tk.Frame(password_frame, bg='white',
                                      highlightbackground=self.colors['border'],
                                      highlightthickness=1)
        password_container.pack(fill=tk.X)
        tk.Label(password_container, text="🔒", font=('Segoe UI', 14),
                bg='white').pack(side=tk.LEFT, padx=(10, 5))
        password_entry = tk.Entry(password_container, font=('Segoe UI', 11),
                                 relief=tk.FLAT, bd=0, show='*', fg=self.colors['text'], bg='white')
        password_entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 10), pady=10)
        
        # Confirm Password
        confirm_frame = tk.Frame(form_container, bg='white')
        confirm_frame.pack(fill=tk.X, pady=8)
        tk.Label(confirm_frame, text="Confirm Password", font=('Segoe UI', 10, 'bold'),
                bg='white', fg=self.colors['text']).pack(anchor=tk.W, pady=(0, 5))
        confirm_container = tk.Frame(confirm_frame, bg='white',
                                     highlightbackground=self.colors['border'],
                                     highlightthickness=1)
        confirm_container.pack(fill=tk.X)
        tk.Label(confirm_container, text="🔒", font=('Segoe UI', 14),
                bg='white').pack(side=tk.LEFT, padx=(10, 5))
        confirm_entry = tk.Entry(confirm_container, font=('Segoe UI', 11),
                                relief=tk.FLAT, bd=0, show='*', fg=self.colors['text'], bg='white')
        confirm_entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 10), pady=10)
        
        # Register button
        def register():
            name = name_entry.get().strip()
            email = email_entry.get().strip()
            username = username_entry.get().strip()
            password = password_entry.get().strip()
            confirm = confirm_entry.get().strip()
            
            if not all([name, username, password, confirm]):
                messagebox.showerror("Error", "Please fill all required fields!")
                return
            
            if password != confirm:
                messagebox.showerror("Error", "Passwords do not match!")
                return
            
            if len(password) < 6:
                messagebox.showerror("Error", "Password must be at least 6 characters!")
                return
            
            success, message = self.db.register_user(name, 'student', username, password, email)
            
            if success:
                messagebox.showinfo("Success", message)
                self.show_login_screen()
            else:
                messagebox.showerror("Error", message)
        
        register_btn = tk.Button(form_container, text="Create Account",
                               font=('Segoe UI', 11, 'bold'),
                               bg=self.colors['success'], fg='black',
                               relief=tk.FLAT, cursor='hand2',
                               padx=40, pady=12, bd=0,
                               activebackground='#1DB954',
                               activeforeground='black',
                               command=register)
        register_btn.pack(pady=(20, 15), fill=tk.X)
        
        register_btn.bind('<Enter>', lambda e: register_btn.config(bg='#1DB954'))
        register_btn.bind('<Leave>', lambda e: register_btn.config(bg=self.colors['success']))
        
        # Back to login
        back_frame = tk.Frame(form_container, bg='white')
        back_frame.pack(pady=(10, 0))
        
        tk.Label(back_frame, text="Already have an account?",
                font=('Segoe UI', 9), bg='white',
                fg=self.colors['text']).pack(side=tk.LEFT, padx=(0, 5))
        
        back_link = tk.Label(back_frame, text="Login here",
                            font=('Segoe UI', 9, 'bold'),
                            bg='white', fg=self.colors['accent'],
                            cursor='hand2')
        back_link.pack(side=tk.LEFT)
        back_link.bind('<Button-1>', lambda e: self.show_login_screen())
        back_link.bind('<Enter>', lambda e: back_link.config(fg=self.colors['secondary']))
        back_link.bind('<Leave>', lambda e: back_link.config(fg=self.colors['accent']))
    
    def show_student_dashboard(self):
        """Display student dashboard"""
        self.clear_window()
        
        # Top bar with modern gradient-like design
        top_bar = tk.Frame(self.root, bg=self.colors['primary'], height=70)
        top_bar.pack(fill=tk.X)
        top_bar.pack_propagate(False)
        
        # User info with icon
        user_frame = tk.Frame(top_bar, bg=self.colors['primary'])
        user_frame.pack(side=tk.LEFT, padx=30, pady=15)
        
        tk.Label(user_frame, text="👋", font=('Segoe UI', 20), 
                bg=self.colors['primary']).pack(side=tk.LEFT, padx=(0, 10))
        
        user_info = tk.Frame(user_frame, bg=self.colors['primary'])
        user_info.pack(side=tk.LEFT)
        
        tk.Label(user_info, text="Welcome back,",
                bg=self.colors['primary'], fg='#D0D0D0',
                font=('Segoe UI', 9)).pack(anchor=tk.W)
        
        tk.Label(user_info, text=self.current_user['name'],
                bg=self.colors['primary'], fg='white',
                font=('Segoe UI', 14, 'bold')).pack(anchor=tk.W)
        
        # Logout button - modern style
        logout_btn = tk.Button(top_bar, text="🚪 Logout", 
                              bg=self.colors['danger'], fg='black',
                              font=('Segoe UI', 10, 'bold'),
                              command=self.show_login_screen, cursor='hand2',
                              relief=tk.FLAT, padx=25, pady=10,
                              activebackground='#E63946',
                              activeforeground='black',
                              bd=0)
        logout_btn.pack(side=tk.RIGHT, padx=30, pady=15)
        
        # Add hover effect
        logout_btn.bind('<Enter>', lambda e: logout_btn.config(bg='#E63946'))
        logout_btn.bind('<Leave>', lambda e: logout_btn.config(bg=self.colors['danger']))
        
        # Notebook for tabs
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)
        
        # Tab 1: My Complaints (Default tab)
        my_complaints_frame = tk.Frame(notebook, bg=self.colors['light'])
        notebook.add(my_complaints_frame, text="My Complaints")
        self.create_my_complaints_tab(my_complaints_frame, notebook)
        
        # Tab 2: Raise Complaint
        raise_complaint_frame = tk.Frame(notebook, bg=self.colors['light'])
        notebook.add(raise_complaint_frame, text="Raise Complaint")
        self.create_raise_complaint_tab(raise_complaint_frame)
        
        # Set My Complaints as the default active tab
        notebook.select(0)
    
    def create_raise_complaint_tab(self, parent):
        """Create raise complaint tab content"""
        # Container
        container = tk.Frame(parent, bg='white')
        container.pack(fill=tk.BOTH, expand=True, padx=30, pady=30)
        
        # Title
        ttk.Label(container, text="Submit New Complaint",
                 style='Header.TLabel').grid(row=0, column=0, columnspan=2,
                                            pady=(0, 20), sticky=tk.W)
        
        # Complaint Title
        ttk.Label(container, text="Title:", font=('Arial', 10)).grid(
            row=1, column=0, sticky=tk.W, pady=10)
        title_entry = ttk.Entry(container, font=('Arial', 10), width=50)
        title_entry.grid(row=1, column=1, pady=10, sticky=tk.W)
        
        # Category
        ttk.Label(container, text="Category:", font=('Arial', 10)).grid(
            row=2, column=0, sticky=tk.W, pady=10)
        
        categories = ["Academic", "Facilities", "Administrative", "IT/Technology",
                     "Cafeteria", "Library", "Sports", "Other"]
        category_var = tk.StringVar(value=categories[0])
        category_menu = ttk.Combobox(container, textvariable=category_var,
                                     values=categories, font=('Arial', 10),
                                     width=47, state='readonly')
        category_menu.grid(row=2, column=1, pady=10, sticky=tk.W)
        
        # Description
        ttk.Label(container, text="Description:", font=('Arial', 10)).grid(
            row=3, column=0, sticky=tk.NW, pady=10)
        
        description_text = scrolledtext.ScrolledText(container, width=50, height=10,
                                                     font=('Arial', 10), wrap=tk.WORD,
                                                     bg='white', fg='black')
        description_text.grid(row=3, column=1, pady=10, sticky=tk.W)
        
        # Submit button
        def submit_complaint():
            title = title_entry.get().strip()
            category = category_var.get()
            description = description_text.get("1.0", tk.END).strip()
            
            if not title or not description:
                messagebox.showerror("Error", "Please fill all fields!")
                return
            
            success, message = self.db.add_complaint(
                title, category, description, self.current_user['id'])
            
            if success:
                messagebox.showinfo("Success", message)
                title_entry.delete(0, tk.END)
                description_text.delete("1.0", tk.END)
                category_var.set(categories[0])
            else:
                messagebox.showerror("Error", message)
        
        submit_btn = ttk.Button(container, text="Submit Complaint",
                               style='Success.TButton', command=submit_complaint)
        submit_btn.grid(row=4, column=1, pady=20, sticky=tk.W)
    
    def create_my_complaints_tab(self, parent, notebook):
        """Create my complaints tab content"""
        # Container
        container = tk.Frame(parent, bg=self.colors['light'])
        container.pack(fill=tk.BOTH, expand=True, padx=30, pady=30)
        
        # Header frame for title and buttons
        header_frame = tk.Frame(container, bg=self.colors['light'])
        header_frame.pack(fill=tk.X, pady=(0, 20))
        
        # Title
        tk.Label(header_frame, text="My Complaints",
                font=('Segoe UI', 18, 'bold'),
                bg=self.colors['light'], fg=self.colors['text']).pack(side=tk.LEFT)
        
        # Button frame on the right
        button_frame = tk.Frame(header_frame, bg=self.colors['light'])
        button_frame.pack(side=tk.RIGHT)
        
        # Raise Complaint button
        raise_complaint_btn = ttk.Button(button_frame, text="+ Raise Complaint",
                                         style='Success.TButton',
                                         command=lambda: notebook.select(1))
        raise_complaint_btn.pack(side=tk.RIGHT, padx=(10, 0))
        
        # Refresh button
        refresh_btn = ttk.Button(button_frame, text="Refresh",
                                style='Primary.TButton',
                                command=lambda: self.load_student_complaints(tree))
        refresh_btn.pack(side=tk.RIGHT)
        
        # Metrics frame with cards
        metrics_frame = tk.Frame(container, bg=self.colors['light'])
        metrics_frame.pack(fill=tk.X, pady=(0, 20))
        
        # Create metric cards with modern design
        self.student_metrics = {}
        metrics_data = [
            ('total_label', 'Total', '0', self.colors['accent'], '📊'),
            ('pending_label', 'Pending', '0', self.colors['danger'], '⏳'),
            ('progress_label', 'In Progress', '0', self.colors['warning'], '🔄'),
            ('resolved_label', 'Resolved', '0', self.colors['success'], '✅')
        ]
        
        for i, (key, title, value, color, icon) in enumerate(metrics_data):
            card = tk.Frame(metrics_frame, bg=color, relief=tk.FLAT,
                           highlightbackground=self.colors['border'],
                           highlightthickness=0)
            card.pack(side=tk.LEFT, padx=8, fill=tk.BOTH, expand=True)
            
            # Inner padding
            inner = tk.Frame(card, bg=color, padx=20, pady=15)
            inner.pack(fill=tk.BOTH, expand=True)
            
            # Icon and title
            header = tk.Frame(inner, bg=color)
            header.pack(fill=tk.X)
            
            tk.Label(header, text=icon, font=('Segoe UI', 20), bg=color).pack(side=tk.LEFT)
            tk.Label(header, text=title, font=('Segoe UI', 10), 
                    bg=color, fg='white').pack(side=tk.LEFT, padx=(10, 0))
            
            # Value
            self.student_metrics[key] = tk.Label(inner, text=value, 
                                                font=('Segoe UI', 28, 'bold'),
                                                bg=color, fg='white')
            self.student_metrics[key].pack(anchor=tk.W, pady=(5, 0))
        
        # Treeview for complaints
        tree_frame = tk.Frame(container, bg=self.colors['light'])
        tree_frame.pack(fill=tk.BOTH, expand=True)
        
        # Scrollbars
        tree_scroll_y = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL)
        tree_scroll_x = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL)
        
        columns = ('ID', 'Title', 'Category', 'Status', 'Date Created')
        tree = ttk.Treeview(tree_frame, columns=columns, show='headings',
                           yscrollcommand=tree_scroll_y.set,
                           xscrollcommand=tree_scroll_x.set)
        
        tree_scroll_y.config(command=tree.yview)
        tree_scroll_x.config(command=tree.xview)
        
        # Column headings
        tree.heading('ID', text='ID')
        tree.heading('Title', text='Title')
        tree.heading('Category', text='Category')
        tree.heading('Status', text='Status')
        tree.heading('Date Created', text='Date Created')
        
        # Column widths
        tree.column('ID', width=50, anchor=tk.CENTER)
        tree.column('Title', width=200)
        tree.column('Category', width=120)
        tree.column('Status', width=100, anchor=tk.CENTER)
        tree.column('Date Created', width=150, anchor=tk.CENTER)
        
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        tree_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        
        # View details button
        def view_details():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("Warning", "Please select a complaint to view!")
                return
            
            complaint_id = tree.item(selected[0])['values'][0]
            self.show_complaint_details(complaint_id, 'student')
        
        view_btn = ttk.Button(container, text="View Details",
                             style='Primary.TButton', command=view_details)
        view_btn.pack(pady=10)
        
        # Load complaints
        self.load_student_complaints(tree)
        
        # Double-click to view details
        tree.bind('<Double-1>', lambda e: view_details())
    
    def load_student_complaints(self, tree):
        """Load student complaints into treeview"""
        # Clear existing items
        for item in tree.get_children():
            tree.delete(item)
        
        # Fetch complaints
        complaints = self.db.get_student_complaints(self.current_user['id'])
        
        # Calculate metrics
        total = len(complaints)
        pending = sum(1 for c in complaints if c[4] == 'Pending')
        in_progress = sum(1 for c in complaints if c[4] == 'In Progress')
        resolved = sum(1 for c in complaints if c[4] == 'Resolved')
        
        # Update metrics labels with modern format
        if hasattr(self, 'student_metrics'):
            self.student_metrics['total_label'].config(text=str(total))
            self.student_metrics['pending_label'].config(text=str(pending))
            self.student_metrics['progress_label'].config(text=str(in_progress))
            self.student_metrics['resolved_label'].config(text=str(resolved))
        
        # Populate treeview
        for complaint in complaints:
            complaint_id, title, category, description, status, staff_response, date_created, date_resolved = complaint
            
            # Format date
            date_str = date_created.split()[0] if date_created else ""
            
            # Insert row
            item_id = tree.insert('', tk.END, values=(
                complaint_id, title, category, status, date_str))
            
            # Color code by status
            if status in self.status_colors:
                tree.tag_configure(status, foreground=self.status_colors[status])
                tree.item(item_id, tags=(status,))
    
    def show_staff_dashboard(self):
        """Display staff dashboard"""
        self.clear_window()
        
        # Top bar with modern design
        top_bar = tk.Frame(self.root, bg=self.colors['primary'], height=70)
        top_bar.pack(fill=tk.X)
        top_bar.pack_propagate(False)
        
        # Staff info with icon
        staff_frame = tk.Frame(top_bar, bg=self.colors['primary'])
        staff_frame.pack(side=tk.LEFT, padx=30, pady=15)
        
        tk.Label(staff_frame, text="👨‍💼", font=('Segoe UI', 20), 
                bg=self.colors['primary']).pack(side=tk.LEFT, padx=(0, 10))
        
        staff_info = tk.Frame(staff_frame, bg=self.colors['primary'])
        staff_info.pack(side=tk.LEFT)
        
        tk.Label(staff_info, text="Staff Dashboard",
                bg=self.colors['primary'], fg='#D0D0D0',
                font=('Segoe UI', 9)).pack(anchor=tk.W)
        
        tk.Label(staff_info, text=self.current_user['name'],
                bg=self.colors['primary'], fg='white',
                font=('Segoe UI', 14, 'bold')).pack(anchor=tk.W)
        
        # Logout button
        logout_btn = tk.Button(top_bar, text="🚪 Logout", 
                              bg=self.colors['danger'], fg='black',
                              font=('Segoe UI', 10, 'bold'),
                              command=self.show_login_screen, cursor='hand2',
                              relief=tk.FLAT, padx=25, pady=10,
                              activebackground='#E63946',
                              activeforeground='black',
                              bd=0)
        logout_btn.pack(side=tk.RIGHT, padx=30, pady=15)
        
        logout_btn.bind('<Enter>', lambda e: logout_btn.config(bg='#E63946'))
        logout_btn.bind('<Leave>', lambda e: logout_btn.config(bg=self.colors['danger']))
        
        # Main container with darker background
        container = tk.Frame(self.root, bg=self.colors['light'])
        container.pack(fill=tk.BOTH, expand=True, padx=30, pady=30)
        
        # Title with modern styling
        title_frame = tk.Frame(container, bg=self.colors['light'])
        title_frame.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(title_frame, text="Manage Complaints",
                font=('Segoe UI', 18, 'bold'),
                bg=self.colors['light'], fg=self.colors['text']).pack(side=tk.LEFT)
        
        # Metrics frame with cards
        metrics_frame = tk.Frame(container, bg=self.colors['light'])
        metrics_frame.pack(fill=tk.X, pady=(0, 20))
        
        # Create metric cards with modern design
        self.staff_metrics = {}
        metrics_data = [
            ('total_label', 'Total', '0', self.colors['accent'], '📊'),
            ('pending_label', 'Pending', '0', self.colors['danger'], '⏳'),
            ('progress_label', 'In Progress', '0', self.colors['warning'], '🔄'),
            ('resolved_label', 'Resolved', '0', self.colors['success'], '✅')
        ]
        
        for i, (key, title, value, color, icon) in enumerate(metrics_data):
            card = tk.Frame(metrics_frame, bg=color, relief=tk.FLAT,
                           highlightbackground=self.colors['border'],
                           highlightthickness=0)
            card.pack(side=tk.LEFT, padx=8, fill=tk.BOTH, expand=True)
            
            # Inner padding
            inner = tk.Frame(card, bg=color, padx=20, pady=15)
            inner.pack(fill=tk.BOTH, expand=True)
            
            # Icon and title
            header = tk.Frame(inner, bg=color)
            header.pack(fill=tk.X)
            
            tk.Label(header, text=icon, font=('Segoe UI', 20), bg=color).pack(side=tk.LEFT)
            tk.Label(header, text=title, font=('Segoe UI', 10), 
                    bg=color, fg='white').pack(side=tk.LEFT, padx=(10, 0))
            
            # Value
            self.staff_metrics[key] = tk.Label(inner, text=value, 
                                              font=('Segoe UI', 28, 'bold'),
                                              bg=color, fg='white')
            self.staff_metrics[key].pack(anchor=tk.W, pady=(5, 0))
        
        # Filters frame with modern design
        filters_container = tk.Frame(container, bg=self.colors['light'])
        filters_container.pack(fill=tk.X, pady=(0, 15))
        
        filters_frame = tk.Frame(filters_container, bg='white', 
                                relief=tk.FLAT, padx=20, pady=15)
        filters_frame.pack(fill=tk.X)
        
        tk.Label(filters_frame, text="🔍", font=('Segoe UI', 16),
                bg='white').pack(side=tk.LEFT, padx=(0, 15))
        
        tk.Label(filters_frame, text="Filter by Category:", bg='white', 
                fg=self.colors['text'], font=('Segoe UI', 10, 'bold')).pack(side=tk.LEFT, padx=(0, 8))
        
        categories = ["All", "Academic", "Facilities", "Administrative",
                     "IT/Technology", "Cafeteria", "Library", "Sports", "Other"]
        category_var = tk.StringVar(value="All")
        category_filter = ttk.Combobox(filters_frame, textvariable=category_var,
                                      values=categories, width=18, state='readonly',
                                      font=('Segoe UI', 10))
        category_filter.pack(side=tk.LEFT, padx=(0, 25))
        
        tk.Label(filters_frame, text="Status:", bg='white', 
                fg=self.colors['text'], font=('Segoe UI', 10, 'bold')).pack(side=tk.LEFT, padx=(0, 8))
        
        statuses = ["All", "Pending", "In Progress", "Resolved"]
        status_var = tk.StringVar(value="All")
        status_filter = ttk.Combobox(filters_frame, textvariable=status_var,
                                    values=statuses, width=18, state='readonly',
                                    font=('Segoe UI', 10))
        status_filter.pack(side=tk.LEFT)
        
        # Treeview for complaints
        tree_frame = tk.Frame(container, bg='white')
        tree_frame.pack(fill=tk.BOTH, expand=True)
        
        # Scrollbars
        tree_scroll_y = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL)
        tree_scroll_x = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL)
        
        columns = ('ID', 'Student', 'Title', 'Category', 'Status', 'Date')
        tree = ttk.Treeview(tree_frame, columns=columns, show='headings',
                           yscrollcommand=tree_scroll_y.set,
                           xscrollcommand=tree_scroll_x.set)
        
        tree_scroll_y.config(command=tree.yview)
        tree_scroll_x.config(command=tree.xview)
        
        # Column headings
        tree.heading('ID', text='ID')
        tree.heading('Student', text='Student')
        tree.heading('Title', text='Title')
        tree.heading('Category', text='Category')
        tree.heading('Status', text='Status')
        tree.heading('Date', text='Date')
        
        # Column widths
        tree.column('ID', width=50, anchor=tk.CENTER)
        tree.column('Student', width=150)
        tree.column('Title', width=200)
        tree.column('Category', width=120)
        tree.column('Status', width=100, anchor=tk.CENTER)
        tree.column('Date', width=120, anchor=tk.CENTER)
        
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        tree_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        
        # Filter function
        def apply_filters():
            self.load_staff_complaints(tree, category_var.get(), status_var.get())
        
        # Bind filter change
        category_filter.bind('<<ComboboxSelected>>', lambda e: apply_filters())
        status_filter.bind('<<ComboboxSelected>>', lambda e: apply_filters())
        
        # Buttons frame
        buttons_frame = tk.Frame(container, bg='white')
        buttons_frame.pack(pady=10)
        
        def view_and_update():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("Warning", "Please select a complaint!")
                return
            
            complaint_id = tree.item(selected[0])['values'][0]
            self.show_complaint_details(complaint_id, 'staff',
                                       lambda: apply_filters())
        
        def delete_complaint():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("Warning", "Please select a complaint!")
                return
            
            if messagebox.askyesno("Confirm", "Delete this complaint?"):
                complaint_id = tree.item(selected[0])['values'][0]
                success, message = self.db.delete_complaint(complaint_id)
                
                if success:
                    messagebox.showinfo("Success", message)
                    apply_filters()
                else:
                    messagebox.showerror("Error", message)
        
        ttk.Button(buttons_frame, text="View & Update",
                  style='Primary.TButton',
                  command=view_and_update).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(buttons_frame, text="Refresh",
                  style='Primary.TButton',
                  command=apply_filters).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(buttons_frame, text="Delete",
                  style='Danger.TButton',
                  command=delete_complaint).pack(side=tk.LEFT, padx=5)
        
        # Load complaints
        self.load_staff_complaints(tree)
        
        # Double-click to view
        tree.bind('<Double-1>', lambda e: view_and_update())
    
    def load_staff_complaints(self, tree, category_filter=None, status_filter=None):
        """Load all complaints for staff view"""
        # Clear existing items
        for item in tree.get_children():
            tree.delete(item)
        
        # Fetch complaints
        complaints = self.db.get_all_complaints(category_filter, status_filter)
        
        # Calculate metrics
        total = len(complaints)
        pending = sum(1 for c in complaints if c[4] == 'Pending')
        in_progress = sum(1 for c in complaints if c[4] == 'In Progress')
        resolved = sum(1 for c in complaints if c[4] == 'Resolved')
        
        # Update metrics labels with modern format
        if hasattr(self, 'staff_metrics'):
            self.staff_metrics['total_label'].config(text=str(total))
            self.staff_metrics['pending_label'].config(text=str(pending))
            self.staff_metrics['progress_label'].config(text=str(in_progress))
            self.staff_metrics['resolved_label'].config(text=str(resolved))
        
        # Populate treeview
        for complaint in complaints:
            cid, title, category, desc, status, response, date_created, date_resolved, student_name, student_email = complaint
            
            # Format date
            date_str = date_created.split()[0] if date_created else ""
            
            # Insert row
            item_id = tree.insert('', tk.END, values=(
                cid, student_name, title, category, status, date_str))
            
            # Color code by status
            if status in self.status_colors:
                tree.tag_configure(status, foreground=self.status_colors[status])
                tree.item(item_id, tags=(status,))
    
    def show_complaint_details(self, complaint_id, user_type, refresh_callback=None):
        """Show detailed view of a complaint"""
        complaint = self.db.get_complaint_by_id(complaint_id)
        
        if not complaint:
            messagebox.showerror("Error", "Complaint not found!")
            return
        
        # Create popup window
        detail_window = tk.Toplevel(self.root)
        detail_window.title("Complaint Details")
        detail_window.geometry("700x600")
        detail_window.resizable(False, False)
        
        # Main container
        container = tk.Frame(detail_window, bg='white', padx=30, pady=20)
        container.pack(fill=tk.BOTH, expand=True)
        
        # Title
        ttk.Label(container, text="Complaint Details",
                 style='Header.TLabel').pack(anchor=tk.W, pady=(0, 20))
        
        # Complaint ID and Status
        info_frame = tk.Frame(container, bg='white')
        info_frame.pack(fill=tk.X, pady=(0, 15))
        
        tk.Label(info_frame, text=f"Complaint ID: #{complaint[0]}",
                bg='white', fg='black', font=('Arial', 11, 'bold')).pack(side=tk.LEFT)
        
        status_label = tk.Label(info_frame, text=complaint[4],
                               bg=self.status_colors.get(complaint[4], 'gray'),
                               fg='black', font=('Arial', 10, 'bold'),
                               padx=10, pady=5)
        status_label.pack(side=tk.RIGHT)
        
        # Student info (for staff view)
        if user_type == 'staff':
            student_frame = tk.Frame(container, bg='#f8f9fa', relief=tk.GROOVE, bd=1)
            student_frame.pack(fill=tk.X, pady=(0, 15), padx=5)
            
            tk.Label(student_frame, text=f"Student: {complaint[9]}",
                    bg='#f8f9fa', fg='black', font=('Arial', 10)).pack(anchor=tk.W, padx=10, pady=5)
            
            if complaint[10]:
                tk.Label(student_frame, text=f"Email: {complaint[10]}",
                        bg='#f8f9fa', fg='black', font=('Arial', 9)).pack(anchor=tk.W, padx=10, pady=(0, 5))
        
        # Title
        tk.Label(container, text="Title:", bg='white', fg='black',
                font=('Arial', 10, 'bold')).pack(anchor=tk.W, pady=(5, 0))
        tk.Label(container, text=complaint[1], bg='white', fg='black',
                font=('Arial', 10), wraplength=600, justify=tk.LEFT).pack(
                    anchor=tk.W, padx=10, pady=(0, 10))
        
        # Category
        tk.Label(container, text="Category:", bg='white', fg='black',
                font=('Arial', 10, 'bold')).pack(anchor=tk.W, pady=(5, 0))
        tk.Label(container, text=complaint[2], bg='white', fg='black',
                font=('Arial', 10)).pack(anchor=tk.W, padx=10, pady=(0, 10))
        
        # Description
        tk.Label(container, text="Description:", bg='white', fg='black',
                font=('Arial', 10, 'bold')).pack(anchor=tk.W, pady=(5, 0))
        
        desc_text = scrolledtext.ScrolledText(container, width=70, height=6,
                                             font=('Arial', 10), wrap=tk.WORD,
                                             state='disabled', bg='white', fg='black')
        desc_text.pack(pady=(5, 10))
        desc_text.config(state='normal')
        desc_text.insert('1.0', complaint[3])
        desc_text.config(state='disabled')
        
        # Staff response section
        tk.Label(container, text="Staff Response:", bg='white', fg='black',
                font=('Arial', 10, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        
        if user_type == 'staff':
            # Editable response
            response_text = scrolledtext.ScrolledText(container, width=70, height=5,
                                                     font=('Arial', 10), wrap=tk.WORD,
                                                     bg='white', fg='black')
            response_text.pack(pady=(5, 10))
            
            if complaint[6]:
                response_text.insert('1.0', complaint[6])
            
            # Status update
            status_frame = tk.Frame(container, bg='white')
            status_frame.pack(fill=tk.X, pady=10)
            
            tk.Label(status_frame, text="Update Status:", bg='white', fg='black',
                    font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=(0, 10))
            
            new_status_var = tk.StringVar(value=complaint[4])
            status_options = ["Pending", "In Progress", "Resolved"]
            status_colors_radio = {
                "Pending": self.status_colors['Pending'],
                "In Progress": self.status_colors['In Progress'],
                "Resolved": self.status_colors['Resolved']
            }
            
            for status in status_options:
                # Create a frame for each radio button with colored label
                radio_frame = tk.Frame(status_frame, bg='white')
                radio_frame.pack(side=tk.LEFT, padx=5)
                
                tk.Radiobutton(radio_frame, text="", variable=new_status_var,
                              value=status, bg='white', font=('Arial', 9)).pack(side=tk.LEFT)
                
                tk.Label(radio_frame, text=status, bg=status_colors_radio[status],
                        fg='black', font=('Arial', 9, 'bold'),
                        padx=8, pady=2).pack(side=tk.LEFT, padx=(2, 0))
            
            # Update button
            def update_complaint():
                new_status = new_status_var.get()
                response = response_text.get("1.0", tk.END).strip()
                
                success, message = self.db.update_complaint(
                    complaint_id, new_status, response)
                
                if success:
                    # Send email notification
                    if complaint[10]:  # If student has email
                        subject = f"Update on Your Complaint #{complaint_id}"
                        email_message = f"""Dear {complaint[9]},

Your complaint has been updated:

Title: {complaint[1]}
New Status: {new_status}

Staff Response:
{response}

Thank you for your patience.

Best regards,
School Administration
"""
                        self.email_notifier.send_notification(
                            complaint[10], subject, email_message)
                    
                    messagebox.showinfo("Success", message)
                    detail_window.destroy()
                    
                    if refresh_callback:
                        refresh_callback()
                else:
                    messagebox.showerror("Error", message)
            
            # Buttons frame for Update and Delete
            buttons_frame = tk.Frame(container, bg='white')
            buttons_frame.pack(pady=10)
            
            ttk.Button(buttons_frame, text="Update Complaint",
                      style='Success.TButton',
                      command=update_complaint).pack(side=tk.LEFT, padx=5)
            
            # Delete button for staff
            def delete_this_complaint():
                if messagebox.askyesno("Confirm Delete", 
                                      f"Are you sure you want to delete complaint #{complaint_id}?\n\nThis action cannot be undone."):
                    success, message = self.db.delete_complaint(complaint_id)
                    
                    if success:
                        messagebox.showinfo("Success", message)
                        detail_window.destroy()
                        
                        if refresh_callback:
                            refresh_callback()
                    else:
                        messagebox.showerror("Error", message)
            
            ttk.Button(buttons_frame, text="Delete Complaint",
                      style='Danger.TButton',
                      command=delete_this_complaint).pack(side=tk.LEFT, padx=5)
        else:
            # Read-only response for student
            response_text = scrolledtext.ScrolledText(container, width=70, height=5,
                                                     font=('Arial', 10), wrap=tk.WORD,
                                                     state='disabled', bg='white', fg='black')
            response_text.pack(pady=(5, 10))
            response_text.config(state='normal')
            
            if complaint[6]:
                response_text.insert('1.0', complaint[6])
            else:
                response_text.insert('1.0', "No response yet...")
            
            response_text.config(state='disabled')
        
        # Dates
        dates_frame = tk.Frame(container, bg='white')
        dates_frame.pack(fill=tk.X, pady=10)
        
        tk.Label(dates_frame, text=f"Created: {complaint[7]}",
                bg='white', font=('Arial', 9), fg='black').pack(side=tk.LEFT)
        
        if complaint[8]:
            tk.Label(dates_frame, text=f"Resolved: {complaint[8]}",
                    bg='white', font=('Arial', 9), fg='black').pack(side=tk.RIGHT)
        
        # Close button
        ttk.Button(container, text="Close", command=detail_window.destroy).pack(pady=10)


def main():
    """Main function to run the application"""
    root = tk.Tk()
    app = ComplaintManagementApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
