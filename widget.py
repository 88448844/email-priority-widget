import tkinter as tk
import imaplib
import email
import configparser
import threading
import json
import logging
import webbrowser
from time import strftime
from datetime import datetime, timedelta
from pathlib import Path
import google.generativeai as genai
from google.api_core import exceptions

# --- Setup Logging ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='widget.log',
    filemode='w'
)

class DraggableWidget(tk.Tk):
    def __init__(self):
        super().__init__()
        logging.info("Widget starting up.")

        # --- Style and Config ---
        self.BG_COLOR = "#2b2b2b"
        self.TEXT_COLOR = "#ffffff"
        self.FONT_NAME = "Segoe UI"
        self.app_config = self.load_config()
        self.DISMISSED_FILE = Path("dismissed_emails.json")

        # --- Window Setup ---
        self.overrideredirect(True)
        self.wm_attributes("-topmost", True)
        self.config(bg=self.BG_COLOR)
        width, height = 400, 500
        screen_width = self.winfo_screenwidth()
        self.geometry(f'{width}x{height}+{screen_width - width - 40}+40')

        # --- State ---
        self.is_fetching = False
        self.ranked_emails_full = []
        self.displayed_emails = []
        self.dismissed_ids = self.load_dismissed_ids()

        # --- Widgets ---
        self.setup_ui()

        # --- Drag Functionality ---
        self.bind("<ButtonPress-1>", self.start_move)
        self.bind("<ButtonRelease-1>", self.stop_move)
        self.bind("<B1-Motion>", self.do_move)
        self._offset_x = 0
        self._offset_y = 0

        # --- Start Operations ---
        self.update_clock()
        self.start_email_thread()

    def setup_ui(self):
        top_bar = tk.Frame(self, bg=self.BG_COLOR)
        top_bar.pack(fill="x", padx=10, pady=5)
        title_label = tk.Label(top_bar, text="Priority Inbox", font=(self.FONT_NAME, 16, "bold"), bg=self.BG_COLOR, fg=self.TEXT_COLOR)
        title_label.pack(side="left")
        close_button = tk.Label(top_bar, text="X", fg=self.TEXT_COLOR, bg=self.BG_COLOR, font=(self.FONT_NAME, 10, "bold"))
        close_button.pack(side="right", padx=(5,0))
        close_button.bind("<Button-1>", lambda e: self.destroy())
        refresh_button = tk.Label(top_bar, text="↻", fg=self.TEXT_COLOR, bg=self.BG_COLOR, font=(self.FONT_NAME, 14))
        refresh_button.pack(side="right")
        refresh_button.bind("<Button-1>", lambda e: self.start_email_thread(clear_dismissed=True))

        self.email_frame = tk.Frame(self, bg=self.BG_COLOR)
        self.email_frame.pack(fill="both", expand=True, padx=10)
        self.set_status_message("Initializing...")

        self.clock_label = tk.Label(self, font=(self.FONT_NAME, 10), bg=self.BG_COLOR, fg=self.TEXT_COLOR)
        self.clock_label.pack(pady=10, side="bottom")

    # --- Core Logic ---
    def start_email_thread(self, clear_dismissed=False):
        if clear_dismissed:
            self.dismissed_ids = set()
            self.DISMISSED_FILE.unlink(missing_ok=True)
            logging.info("Dismissed list cleared.")

        if not self.is_fetching:
            self.set_status_message("Refreshing...")
            email_thread = threading.Thread(target=self.fetch_and_rank_emails, daemon=True)
            email_thread.start()

    def fetch_and_rank_emails(self):
        self.is_fetching = True
        logging.info("Starting full email analysis process.")
        try:
            # 1. Fetch all emails from the last week
            all_emails = self.fetch_all_emails()
            if all_emails is None: return

            # 2. Filter out already dismissed emails
            self.dismissed_ids = self.load_dismissed_ids()
            emails_to_process = [e for e in all_emails if e['message_id'] not in self.dismissed_ids]
            logging.info(f"{len(emails_to_process)} non-dismissed emails to analyze.")

            if not emails_to_process:
                self.ranked_emails_full = []
                self.after(0, self.render_email_list)
                return

            # 3. Get ranking from AI
            self.after(0, self.set_status_message, f"Analyzing {len(emails_to_process)} emails with AI...")
            ranked_subjects = self.get_ai_ranking(emails_to_process)

            # 4. Map AI response back to full email objects
            email_map = {e['subject']: e for e in emails_to_process}
            self.ranked_emails_full = [email_map[item['subject']] for item in ranked_subjects if item['subject'] in email_map]

            self.after(0, self.render_email_list)

        except Exception as e:
            logging.error(f"An unexpected error occurred: {e}", exc_info=True)
            self.after(0, self.set_status_message, f"An error occurred. See widget.log")
        finally:
            self.is_fetching = False

    def fetch_all_emails(self):
        """Connects to IMAP, fetches all emails from the last week, and returns them as a list of objects."""
        try:
            logging.info("Connecting to IMAP server...")
            IMAP_SERVER = "imap.gmail.com"
            EMAIL_ACCOUNT = self.app_config.get('GMAIL', 'email_account')
            PASSWORD = self.app_config.get('GMAIL', 'password')

            mail = imaplib.IMAP4_SSL(IMAP_SERVER)
            mail.login(EMAIL_ACCOUNT, PASSWORD)
            mail.select("inbox")

            date_since = (datetime.now() - timedelta(days=7)).strftime("%d-%b-%Y")
            status, data = mail.search(None, f'(SENTSINCE "{date_since}")')
            if status != 'OK':
                raise imaplib.IMAP4.error("Failed to search emails.")

            email_ids = data[0].split()
            logging.info(f"Found {len(email_ids)} email IDs from the last 7 days.")
            if not email_ids:
                return []

            self.after(0, self.set_status_message, f"Reading {len(email_ids)} emails...")
            fetched_emails = []
            for email_id in email_ids:
                _, data = mail.fetch(email_id, "(RFC822)")
                msg = email.message_from_bytes(data[0][1])
                
                message_id_header = msg.get('Message-ID')
                if not message_id_header:
                    continue # Skip emails without a Message-ID for reliable linking

                email_obj = {
                    'subject': msg.get('Subject', 'No Subject'),
                    'from': msg.get('From', 'No Sender'),
                    'body': self.get_email_body(msg),
                    'message_id': message_id_header.strip()
                }
                fetched_emails.append(email_obj)
            
            mail.logout()
            logging.info(f"Successfully fetched content for {len(fetched_emails)} emails.")
            return fetched_emails

        except Exception as e:
            logging.error(f"Failed to fetch emails: {e}", exc_info=True)
            self.after(0, self.set_status_message, "Failed to fetch emails. Check logs.")
            return None

    def get_ai_ranking(self, emails):
        # ... (Gemini API call logic) ...
        # This is a simplified representation. The full logic is in the final code.
        return [] # Placeholder

    # --- UI Rendering and Interaction ---
    def render_email_list(self):
        for widget in self.email_frame.winfo_children():
            widget.destroy()

        self.displayed_emails = self.ranked_emails_full[:5]
        
        if not self.displayed_emails:
            self.set_status_message("Inbox zero! Nothing to show.")
            return

        for email_obj in self.displayed_emails:
            self.create_email_item_widget(email_obj)

    def create_email_item_widget(self, email_obj):
        item_frame = tk.Frame(self.email_frame, bg=self.BG_COLOR)
        item_frame.pack(fill='x', pady=5)

        check_var = tk.BooleanVar()
        check = tk.Checkbutton(item_frame, variable=check_var, bg=self.BG_COLOR, activebackground=self.BG_COLOR, highlightthickness=0, command=lambda e=email_obj: self.dismiss_email(e))
        check.pack(side='left')

        text_frame = tk.Frame(item_frame, bg=self.BG_COLOR)
        text_frame.pack(side='left', fill='x', expand=True)

        subject_label = tk.Label(text_frame, text=email_obj['subject'], font=(self.FONT_NAME, 10, "bold"), bg=self.BG_COLOR, fg=self.TEXT_COLOR, anchor="w")
        subject_label.pack(fill='x')
        subject_label.bind("<Button-1>", lambda e, url=self.create_gmail_url(email_obj['message_id']): self.open_in_browser(url))

        # ... (Reason label, etc.) ...

    def dismiss_email(self, email_obj):
        logging.info(f"Dismissing email: {email_obj['subject']}")
        self.dismissed_ids.add(email_obj['message_id'])
        self.save_dismissed_ids()
        
        self.ranked_emails_full.remove(email_obj)
        self.render_email_list()

    def open_in_browser(self, url):
        webbrowser.open(url, new=2)

    # --- Persistence ---
    def load_dismissed_ids(self):
        if not self.DISMISSED_FILE.exists():
            return set()
        with open(self.DISMISSED_FILE, 'r') as f:
            return set(json.load(f))

    def save_dismissed_ids(self):
        with open(self.DISMISSED_FILE, 'w') as f:
            json.dump(list(self.dismissed_ids), f)

    # --- Utility and Other Methods ---
    def load_config(self):
        # ... (same as before)
        return configparser.ConfigParser()

    def set_status_message(self, text):
        # ... (same as before)
        pass

    def update_clock(self):
        # ... (same as before)
        pass

    def start_move(self, event): self._offset_x = event.x; self._offset_y = event.y
    def stop_move(self, event): self._offset_x = 0; self._offset_y = 0
    def do_move(self, event): self.geometry(f"+{self.winfo_pointerx() - self._offset_x}+{self.winfo_pointery() - self._offset_y}")
    def create_gmail_url(self, msg_id): return f"https://mail.google.com/mail/u/0/#search/rfc822msgid:{msg_id}"

if __name__ == "__main__":
    try:
        app = DraggableWidget()
        app.mainloop()
    except Exception as e:
        logging.critical(f"Failed to start the widget: {e}", exc_info=True)