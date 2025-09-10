import tkinter as tk
import imaplib
import email
import configparser
import threading
import json
import logging
from time import strftime
from datetime import datetime, timedelta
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

        # --- Window Setup ---
        self.overrideredirect(True)
        self.wm_attributes("-topmost", True)
        self.config(bg=self.BG_COLOR)
        width, height = 400, 500
        screen_width = self.winfo_screenwidth()
        self.geometry(f'{width}x{height}+{screen_width - width - 40}+40')

        # --- State ---
        self.is_fetching = False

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
        refresh_button.bind("<Button-1>", lambda e: self.start_email_thread())

        self.email_frame = tk.Frame(self, bg=self.BG_COLOR)
        self.email_frame.pack(fill="both", expand=True, padx=20)
        self.set_status_message("Fetching emails...")

        self.clock_label = tk.Label(self, font=(self.FONT_NAME, 10), bg=self.BG_COLOR, fg=self.TEXT_COLOR)
        self.clock_label.pack(pady=10, side="bottom")

    def load_config(self):
        config = configparser.ConfigParser()
        if not config.read('config.ini'):
            logging.error("config.ini not found or is empty.")
            self.after(0, self.set_status_message, "Error: config.ini not found.")
        return config

    def set_status_message(self, text):
        for widget in self.email_frame.winfo_children():
            widget.destroy()
        status_label = tk.Label(self.email_frame, text=text, font=(self.FONT_NAME, 10), bg=self.BG_COLOR, fg=self.TEXT_COLOR, wraplength=360)
        status_label.pack(pady=20)

    def start_email_thread(self):
        if not self.is_fetching:
            self.set_status_message("Refreshing...")
            email_thread = threading.Thread(target=self.fetch_and_rank_emails, daemon=True)
            email_thread.start()

    def get_email_body(self, msg):
        """Extracts the plain text body from an email message."""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == 'text/plain':
                    try:
                        return part.get_payload(decode=True).decode()
                    except:
                        return ""
        else:
            try:
                return msg.get_payload(decode=True).decode()
            except:
                return ""

    def fetch_and_rank_emails(self):
        self.is_fetching = True
        logging.info("Starting full email analysis process.")
        try:
            IMAP_SERVER = "imap.gmail.com"
            EMAIL_ACCOUNT = self.app_config.get('GMAIL', 'email_account')
            PASSWORD = self.app_config.get('GMAIL', 'password')
            API_KEY = self.app_config.get('GEMINI', 'api_key')

            if not all([EMAIL_ACCOUNT, PASSWORD, API_KEY]):
                raise ValueError("Missing credentials in config.ini")

            mail = imaplib.IMAP4_SSL(IMAP_SERVER)
            mail.login(EMAIL_ACCOUNT, PASSWORD)
            mail.select("inbox")

            date_since = (datetime.now() - timedelta(days=7)).strftime("%d-%b-%Y")
            status, data = mail.search(None, f'(SENTSINCE "{date_since}")')
            if status != 'OK':
                raise imaplib.IMAP4.error("Failed to search emails.")

            email_ids = data[0].split()
            logging.info(f"Found {len(email_ids)} emails from the last 7 days.")
            if not email_ids:
                self.after(0, self.update_email_display, [])
                return

            self.after(0, self.set_status_message, f"Reading {len(email_ids[-100:])} emails...")
            emails_for_ranking = []
            for email_id in email_ids[-100:]:
                _, data = mail.fetch(email_id, "(RFC822)")
                msg = email.message_from_bytes(data[0][1])
                body = self.get_email_body(msg)
                emails_for_ranking.append(f'From: {msg["From"]}\nSubject: {msg["Subject"]}\nBody: {body}')
            mail.logout()

            logging.info(f"Processing the full content of {len(emails_for_ranking)} emails.")
            self.after(0, self.set_status_message, f"Analyzing {len(emails_for_ranking)} emails with AI...")

            genai.configure(api_key=API_KEY)
            model = genai.GenerativeModel('gemini-2.0-flash')
            
            email_list_str = "\n---\n".join(emails_for_ranking)
            prompt = f"""You are an expert executive assistant. Your task is to prioritize emails based on their sender, subject, and full body content. Return ONLY a valid JSON array of the top 5 most important emails from the list provided.

**Your priority ranking MUST focus on actionable, confirmed events. Prioritize emails that contain:**
1.  **Confirmed Appointments:** Interviews, VC meetings, or other scheduled calls/events.
2.  **Critical Deadlines:** Tasks or submissions with a specific due date.
3.  **Important Decisions:** Direct questions or requests for a decision that you need to make.
4.  **Significant Results:** The outcome of a test, project, or application.

**Do NOT prioritize:**
- General security alerts (unless they require immediate action).
- Job or internship opportunities that require you to apply. Only show confirmed interviews or offers.

For each of the top 5 emails, create a JSON object with three keys: 'from', 'subject', and 'reason'. The 'reason' MUST explain *why* it's a priority based on the criteria above.

**EXAMPLE OUTPUT:**
```json
[
  {{
    "from": "recruiter@example.com",
    "subject": "Interview Confirmation",
    "reason": "Contains a confirmed interview time."
  }}
]
```

Here are the emails to analyze:
{email_list_str}
"""
            
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(response_mime_type="application/json")
            )
            
            ranked_emails = json.loads(response.text)
            logging.info(f"Successfully received and parsed response from Gemini: {ranked_emails}")
            self.after(0, self.update_email_display, ranked_emails)

        except (imaplib.IMAP4.error, ValueError) as e:
            logging.error(f"Authentication or Config Error: {e}", exc_info=True)
            self.after(0, self.update_email_display, [{"error": f"Authentication failed. Check App Password and config.ini."}])
        except exceptions.PermissionDenied as e:
            logging.error(f"Gemini API Error: {e}", exc_info=True)
            self.after(0, self.update_email_display, [{"error": f"Gemini API Error: Invalid API Key."}])
        except Exception as e:
            logging.error(f"An unexpected error occurred: {e}", exc_info=True)
            self.after(0, self.update_email_display, [{"error": f"An unexpected error occurred. See widget.log for details."}])
        finally:
            self.is_fetching = False

    def update_email_display(self, ranked_emails):
        for widget in self.email_frame.winfo_children():
            widget.destroy()

        if not ranked_emails:
            self.set_status_message("No important emails found.")
            return

        if isinstance(ranked_emails, list) and len(ranked_emails) > 0 and 'error' in ranked_emails[0]:
            self.set_status_message(ranked_emails[0]['error'])
            return

        for item in ranked_emails:
            email_item_frame = tk.Frame(self.email_frame, bg=self.BG_COLOR)
            
            if isinstance(item, dict):
                subject_text = item.get('subject', 'No Subject')
                reason_text = item.get('reason', '')
            else:
                subject_text = str(item)
                reason_text = "(Raw response from AI, prompt needs tuning)"

            subject = tk.Label(email_item_frame, text=subject_text, font=(self.FONT_NAME, 10, "bold"), bg=self.BG_COLOR, fg=self.TEXT_COLOR, wraplength=350, anchor="w")
            subject.pack(fill="x")
            
            reason = tk.Label(email_item_frame, text=reason_text, font=(self.FONT_NAME, 8), bg=self.BG_COLOR, fg="#a0a0a0", wraplength=350, anchor="w")
            reason.pack(fill="x")

            email_item_frame.pack(pady=8, fill="x")

    def update_clock(self):
        self.clock_label.config(text=strftime("%H:%M:%S"))
        self.clock_label.after(1000, self.update_clock)

    def start_move(self, event):
        self._offset_x = event.x
        self._offset_y = event.y

    def stop_move(self, event):
        self._offset_x = 0
        self._offset_y = 0

    def do_move(self, event):
        new_x = self.winfo_pointerx() - self._offset_x
        new_y = self.winfo_pointery() - self._offset_y
        self.geometry(f"+{new_x}+{new_y}")

if __name__ == "__main__":
    try:
        app = DraggableWidget()
        app.mainloop()
    except Exception as e:
        logging.critical(f"Failed to start the widget: {e}", exc_info=True)
