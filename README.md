# AI Email Priority Widget

A simple, elegant desktop widget that uses AI to analyze and prioritize your recent emails, displaying the most important ones directly on your screen.

## Features

- **Always-on-Top Interface:** Sits on your desktop like a native widget.
- **AI-Powered Prioritization:** Uses Google's Gemini model to read and rank your emails based on intelligent criteria.
- **Customizable Priorities:** The AI is instructed to look for confirmed appointments, deadlines, important decisions, and significant results.
- **Secure:** Your credentials are kept locally in a `config.ini` file that is never uploaded to Git.
- **Easy Refresh:** A refresh button allows you to re-fetch and re-analyze your emails at any time.
- **Robust Logging:** Creates a `widget.log` file for easy debugging.

## Prerequisites

Before you begin, ensure you have the following installed and set up:

- Python 3.7+
- `pip` (Python's package installer)
- Git
- A Google Account for Gmail and for generating a Gemini API key.

## Setup Instructions

Follow these steps to get the widget running on your machine.

### 1. Clone the Repository

```bash
git clone https://github.com/88448844/email-priority-widget.git
cd email-priority-widget
```

### 2. Create a Virtual Environment

It's highly recommended to use a virtual environment to manage dependencies.

```bash
# On Windows
python -m venv venv
venv\Scripts\activate

# On macOS/Linux
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

Install the required Python packages using the `requirements.txt` file.

```bash
pip install -r requirements.txt
```

### 4. Configure Your Credentials

You need to provide your Gmail and Gemini API credentials.

1.  **Create the config file:** Make a copy of the example file and name it `config.ini`.
    ```bash
    # On Windows
    copy config.ini.example config.ini

    # On macOS/Linux
    cp config.ini.example config.ini
    ```
2.  **Edit `config.ini`** and fill in the following details:
    - `api_key`: Your API key from Google AI Studio.
    - `email_account`: Your full Gmail address.
    - `password`: A **Gmail App Password**. You must generate this in your Google Account's security settings. Your regular password will not work.

### 5. Run the Widget

Once everything is set up, you can run the widget with the following command:

```bash
python widget.py
```

## How to Use

- **Move:** Click and drag the widget to place it anywhere on your screen.
- **Refresh:** Click the `↻` icon to fetch and re-analyze your emails.
- **Close:** Click the `X` icon to close the widget.
