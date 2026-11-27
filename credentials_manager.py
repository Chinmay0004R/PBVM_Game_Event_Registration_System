import os
import secrets
import sqlite3
import sys
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from werkzeug.security import generate_password_hash


def find_project_dir() -> Path:
    """Locate the college_events directory relative to the executable or script."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
    else:
        exe_dir = Path(__file__).resolve().parent

    candidates = [
        exe_dir / "college_events",
        exe_dir,
        exe_dir.parent / "college_events",
    ]
    for c in candidates:
        if (c / "app.py").exists():
            return c
    return exe_dir / "college_events"


PROJECT_DIR = find_project_dir()
ENV_PATH = PROJECT_DIR / ".env"
DB_PATH = PROJECT_DIR / "instance" / "events.db"

DEFAULTS = {
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "admin123",
    "UPI_ID": "pbvm.techrex@upi",
    "UPI_PAYEE_NAME": "PBVM TECHREX 2027",
    "DATABASE_URL": "",
    "SECRET_KEY": "pbvm-pandurtitha-sports-2027-secret-key",
}


def load_env_values() -> dict:
    values = dict(DEFAULTS)
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k in values:
                values[k] = v
    return values


def save_credentials(values: dict) -> str:
    PROJECT_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        "# PBVM Game Event Registration System Credentials",
        f"ADMIN_USERNAME={values['ADMIN_USERNAME']}",
        f"ADMIN_PASSWORD={values['ADMIN_PASSWORD']}",
        f"UPI_ID={values['UPI_ID']}",
        f"UPI_PAYEE_NAME={values['UPI_PAYEE_NAME']}",
        f"SECRET_KEY={values['SECRET_KEY']}",
    ]
    if values["DATABASE_URL"].strip():
        lines.append(f"DATABASE_URL={values['DATABASE_URL'].strip()}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    db_note = "Saved to .env."
    if DB_PATH.exists():
        conn = sqlite3.connect(DB_PATH)
        try:
            cur = conn.cursor()
            pw_hash = generate_password_hash(values["ADMIN_PASSWORD"])
            cur.execute("SELECT id FROM admin ORDER BY id ASC LIMIT 1")
            row = cur.fetchone()
            if row:
                cur.execute(
                    "UPDATE admin SET username = ?, password_hash = ? WHERE id = ?",
                    (values["ADMIN_USERNAME"], pw_hash, row[0]),
                )
            else:
                cur.execute(
                    "INSERT INTO admin (username, password_hash) VALUES (?, ?)",
                    (values["ADMIN_USERNAME"], pw_hash),
                )
            conn.commit()
            db_note = "Saved to .env and updated admin credentials in events.db!"
        finally:
            conn.close()
    return db_note


class CredentialsApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PBVM Credentials & Admin Manager")
        self.root.geometry("540x470")
        self.root.resizable(False, False)

        data = load_env_values()

        header = tk.Frame(root, bg="#16325b", pady=12)
        header.pack(fill="x")
        tk.Label(
            header,
            text="PBVM Pandurtitha — Credentials Manager",
            bg="#16325b",
            fg="#ffffff",
            font=("Segoe UI", 13, "bold"),
        ).pack()
        tk.Label(
            header,
            text=f"Config file: {ENV_PATH}",
            bg="#16325b",
            fg="#e09f3e",
            font=("Segoe UI", 8),
        ).pack()

        form = ttk.Frame(root, padding=18)
        form.pack(fill="both", expand=True)

        self.vars = {}
        fields = [
            ("ADMIN_USERNAME", "Admin Username", False),
            ("ADMIN_PASSWORD", "Admin Password", True),
            ("UPI_ID", "College UPI ID", False),
            ("UPI_PAYEE_NAME", "UPI Payee Name", False),
            ("DATABASE_URL", "Neon DB URL (optional, blank = SQLite)", False),
            ("SECRET_KEY", "Flask Secret Key", False),
        ]

        for idx, (key, label, is_secret) in enumerate(fields):
            ttk.Label(form, text=label, font=("Segoe UI", 9, "bold")).grid(
                row=idx * 2, column=0, sticky="w", pady=(4, 1)
            )
            var = tk.StringVar(value=data.get(key, ""))
            self.vars[key] = var

            row_frame = ttk.Frame(form)
            row_frame.grid(row=idx * 2 + 1, column=0, sticky="ew", pady=(0, 6))
            row_frame.columnconfigure(0, weight=1)

            entry = ttk.Entry(row_frame, textvariable=var, show="*" if is_secret else "", width=52)
            entry.grid(row=0, column=0, sticky="ew")

            if is_secret:
                def toggle_pw(e=entry):
                    e.config(show="" if e.cget("show") == "*" else "*")
                ttk.Button(row_frame, text="Show", width=7, command=toggle_pw).grid(
                    row=0, column=1, padx=(6, 0)
                )
            elif key == "SECRET_KEY":
                def gen_key(v=var):
                    v.set(secrets.token_hex(24))
                ttk.Button(row_frame, text="Generate", width=9, command=gen_key).grid(
                    row=0, column=1, padx=(6, 0)
                )

        form.columnconfigure(0, weight=1)

        btn_frame = ttk.Frame(root, padding=(18, 0, 18, 10))
        btn_frame.pack(fill="x")

        ttk.Button(
            btn_frame, text="Save All Credentials", command=self.on_save
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))
        ttk.Button(
            btn_frame, text="Close", command=root.destroy
        ).pack(side="right", expand=True, fill="x", padx=(6, 0))

        footer = tk.Frame(root, bg="#0f2342", pady=8)
        footer.pack(fill="x", side="bottom")
        credit = tk.Label(
            footer,
            text="Made with ♥ by Chinmay Murkar (GitHub)",
            bg="#0f2342",
            fg="#e09f3e",
            cursor="hand2",
            font=("Segoe UI", 9, "underline"),
        )
        credit.pack()
        credit.bind("<Button-1>", lambda _e: webbrowser.open("https://github.com/Chinmay0004R"))

    def on_save(self) -> None:
        values = {k: v.get().strip() for k, v in self.vars.items()}
        if not values["ADMIN_USERNAME"] or not values["ADMIN_PASSWORD"]:
            messagebox.showerror("Validation Error", "Admin Username and Password cannot be empty.")
            return
        if not values["SECRET_KEY"]:
            values["SECRET_KEY"] = secrets.token_hex(24)
            self.vars["SECRET_KEY"].set(values["SECRET_KEY"])

        try:
            msg = save_credentials(values)
            messagebox.showinfo("Saved", msg)
        except Exception as exc:
            messagebox.showerror("Error", f"Failed to save credentials:\n{exc}")


if __name__ == "__main__":
    root = tk.Tk()
    CredentialsApp(root)
    root.mainloop()
