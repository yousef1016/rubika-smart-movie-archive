import threading
import sys
import queue

import customtkinter as ctk
import pandas as pd

from src.broadcaster import Broadcaster
from src.cluster_engine import ClusterEngine
from src.config import DEFAULT_CHANNEL_URL, SEND_LOG_PATH
from src.crawler import RubikaCrawler
from src.data_store import DataStore
from src.session_manager import SessionManager

# Modern Appearance Settings
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


# ─── Custom UI Widgets ───────────────────────────────────────────────

class CTkSpinbox(ctk.CTkFrame):
    """A custom modern spinbox for CustomTkinter."""

    def __init__(self, *args, width=300, height=32, step_size=5, initial_value=20, **kwargs):
        super().__init__(*args, width=width, height=height, **kwargs)
        self.step_size = step_size

        self.grid_columnconfigure((0, 2), weight=0)
        self.grid_columnconfigure(1, weight=1)

        self.btn_sub = ctk.CTkButton(
            self,
            text="-",
            font=ctk.CTkFont(size=18, weight="bold"),
            width=40,
            height=height - 6,
            command=self.subtract,
        )
        self.btn_sub.grid(row=0, column=0, padx=(3, 0), pady=3)

        self.entry = ctk.CTkEntry(self, height=height - 6, border_width=0, justify="center")
        self.entry.grid(row=0, column=1, padx=3, pady=3, sticky="ew")
        self.entry.insert(0, str(initial_value))

        self.btn_add = ctk.CTkButton(
            self,
            text="+",
            font=ctk.CTkFont(size=16, weight="bold"),
            width=40,
            height=height - 6,
            command=self.add,
        )
        self.btn_add.grid(row=0, column=2, padx=(0, 3), pady=3)

    def add(self):
        try:
            val = int(self.entry.get()) + self.step_size
            self.entry.delete(0, "end")
            self.entry.insert(0, str(val))
        except ValueError:
            pass

    def subtract(self):
        try:
            val = int(self.entry.get()) - self.step_size
            if val < 1:
                val = 1
            self.entry.delete(0, "end")
            self.entry.insert(0, str(val))
        except ValueError:
            pass

    def get(self) -> int:
        try:
            return int(self.entry.get())
        except ValueError:
            return 20


# ─── Thread-Safe Logger ──────────────────────────────────────────────

class PrintLogger:
    """Drops prints into a thread-safe queue instead of touching the GUI directly."""

    def __init__(self, log_queue):
        self.log_queue = log_queue

    def write(self, message):
        self.log_queue.put(message)

    def flush(self):
        pass


# ─── Main GUI Application ────────────────────────────────────────────

class SmartArchiveApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Rubika Smart Movie Archive 🎬")
        self.geometry("1000x680")
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Core Components
        self.store = DataStore()
        self.df = None
        self.masterpieces = []
        self.session = None

        # State Locks
        self.is_busy = False
        self.log_queue = queue.Queue()

        self._build_ui()
        sys.stdout = PrintLogger(self.log_queue)

        # Start checking the queue for new messages
        self.after(100, self._process_log_queue)

        # Load previous broadcast stats on startup
        self._refresh_broadcast_stats()

        print("✔ System is ready with the optimized architecture.")
        print("Please configure the settings and select an operation...\n")

    def _build_ui(self):
        # --- Left Panel (Controls) ---
        self.control_frame = ctk.CTkFrame(self, width=350, corner_radius=10)
        self.control_frame.grid(row=0, column=0, padx=15, pady=15, sticky="nsew")

        # Target Settings
        ctk.CTkLabel(
            self.control_frame, text="Target Settings", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(pady=(15, 5), padx=15, anchor="w")
        ctk.CTkLabel(self.control_frame, text="Channel URL:").pack(anchor="w", padx=15)
        self.channel_var = ctk.StringVar(value=DEFAULT_CHANNEL_URL)
        ctk.CTkEntry(self.control_frame, textvariable=self.channel_var, width=300).pack(padx=15, pady=5)

        ctk.CTkLabel(self.control_frame, text="Number of Posts to Crawl:").pack(anchor="w", padx=15, pady=(5, 0))
        self.post_count_spinbox = CTkSpinbox(self.control_frame, width=300, step_size=5, initial_value=20)
        self.post_count_spinbox.pack(padx=15, pady=5)

        # Crawler Actions
        ctk.CTkLabel(
            self.control_frame, text="Data Operations", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(pady=(20, 5), padx=15, anchor="w")
        self.btn_crawl = ctk.CTkButton(
            self.control_frame, text="Start New Crawl 🚀", command=self.run_crawler_thread
        )
        self.btn_crawl.pack(fill="x", padx=15, pady=5)
        self.btn_load = ctk.CTkButton(
            self.control_frame,
            text="Load Offline Data (CSV) 📂",
            fg_color="gray",
            hover_color="#555555",
            command=self.run_load_data,
        )
        self.btn_load.pack(fill="x", padx=15, pady=5)

        # Broadcaster Actions
        ctk.CTkLabel(
            self.control_frame, text="Broadcaster Engine", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(pady=(20, 5), padx=15, anchor="w")
        ctk.CTkLabel(self.control_frame, text="Contact IDs (Comma-separated):").pack(anchor="w", padx=15)
        self.ids_var = ctk.StringVar()
        ctk.CTkEntry(self.control_frame, textvariable=self.ids_var, width=300).pack(padx=15, pady=5)
        self.btn_send_list = ctk.CTkButton(
            self.control_frame, text="Send to ID List 📨", command=self.run_send_list_thread
        )
        self.btn_send_list.pack(fill="x", padx=15, pady=5)
        self.btn_send_all = ctk.CTkButton(
            self.control_frame, text="Broadcast (All Contacts) 📢", command=self.run_send_all_thread
        )
        self.btn_send_all.pack(fill="x", padx=15, pady=5)

        # Exit
        self.btn_exit = ctk.CTkButton(
            self.control_frame,
            text="Exit & Close Browser ❌",
            fg_color="#C62828",
            hover_color="#b71c1c",
            command=self.on_closing,
        )
        self.btn_exit.pack(side="bottom", fill="x", padx=15, pady=15)

        # --- Right Panel (Tabs) ---
        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=0, column=1, padx=(0, 15), pady=15, sticky="nsew")

        self.tab_console = self.tabview.add("Live Console 💻")
        self.tab_health = self.tabview.add("Data Health Dashboard 📊")

        # Tab 1: Console
        self.tab_console.grid_rowconfigure(0, weight=1)
        self.tab_console.grid_columnconfigure(0, weight=1)
        self.console_output = ctk.CTkTextbox(
            self.tab_console, font=ctk.CTkFont(family="Consolas", size=13), text_color="#00FF41"
        )
        self.console_output.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
        self.console_output.configure(state="disabled")

        # Tab 2: Health Dashboard
        self.tab_health.grid_columnconfigure(0, weight=1)

        self.crawl_frame = ctk.CTkFrame(self.tab_health)
        self.crawl_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        ctk.CTkLabel(
            self.crawl_frame, text="🕷️ Crawler Metrics", font=("Arial", 16, "bold")
        ).pack(anchor="w", padx=10, pady=5)
        self.lbl_crawl_stats = ctk.CTkLabel(
            self.crawl_frame, text="No crawl data yet. Start a new crawl.", justify="left", font=("Arial", 14)
        )
        self.lbl_crawl_stats.pack(anchor="w", padx=10, pady=10)

        self.cluster_frame = ctk.CTkFrame(self.tab_health)
        self.cluster_frame.grid(row=1, column=0, padx=10, pady=10, sticky="ew")
        ctk.CTkLabel(
            self.cluster_frame, text="🤖 Clustering Metrics", font=("Arial", 16, "bold")
        ).pack(anchor="w", padx=10, pady=5)
        self.lbl_cluster_stats = ctk.CTkLabel(
            self.cluster_frame, text="No cluster data yet. Crawl or load data.", justify="left", font=("Arial", 14)
        )
        self.lbl_cluster_stats.pack(anchor="w", padx=10, pady=10)

        self.broadcast_frame = ctk.CTkFrame(self.tab_health)
        self.broadcast_frame.grid(row=2, column=0, padx=10, pady=10, sticky="ew")
        ctk.CTkLabel(
            self.broadcast_frame, text="📢 Broadcast Metrics", font=("Arial", 16, "bold")
        ).pack(anchor="w", padx=10, pady=5)
        self.lbl_broadcast_stats = ctk.CTkLabel(
            self.broadcast_frame, text="No broadcast data yet.", justify="left", font=("Arial", 14)
        )
        self.lbl_broadcast_stats.pack(anchor="w", padx=10, pady=10)

    # ─── Dashboard Update Logic ──────────────────────────────────────

    def update_crawl_stats_ui(self, stats):
        text = (
            f"• Total Posts Scanned:\t{stats['scanned']}\n"
            f"• Valid Movies Kept:\t{stats['valid']}\n"
            f"• Duplicates Removed:\t{stats['duplicates']}\n"
            f"• Defective/Missing Info:\t{stats['defective']}"
        )
        self.after(0, lambda: self.lbl_crawl_stats.configure(text=text))

    def update_cluster_stats_ui(self, summary_text):
        self.after(0, lambda: self.lbl_cluster_stats.configure(text=summary_text))

    def update_broadcast_stats_ui(self, total, sent, failed):
        text = (
            f"• Total Messages Attempted:\t{total}\n"
            f"• Successfully Sent:\t\t{sent}\n"
            f"• Failed to Send:\t\t{failed}"
        )
        self.after(0, lambda: self.lbl_broadcast_stats.configure(text=text))

    def _refresh_broadcast_stats(self):
        """Reads the send log CSV and updates the dashboard."""
        try:
            if SEND_LOG_PATH.exists():
                log_df = pd.read_csv(SEND_LOG_PATH)
                total = len(log_df)
                sent = len(log_df[log_df["status"] == "sent"])
                failed = len(log_df[log_df["status"] == "failed"])
                self.update_broadcast_stats_ui(total, sent, failed)
        except Exception:
            pass

    # ─── GUI Updater Loop ────────────────────────────────────────────

    def _process_log_queue(self):
        """Safely updates the text widget from the main thread."""
        while not self.log_queue.empty():
            msg = self.log_queue.get()
            self.console_output.configure(state="normal")
            self.console_output.insert(ctk.END, msg)
            self.console_output.see(ctk.END)
            self.console_output.configure(state="disabled")

        self.after(100, self._process_log_queue)

    # ─── Thread Wrappers & Locks ─────────────────────────────────────

    def run_crawler_thread(self):
        if not self.is_busy:
            threading.Thread(target=self._task_wrapper, args=(self._process_crawl,), daemon=True).start()

    def run_send_list_thread(self):
        if not self.is_busy:
            threading.Thread(target=self._task_wrapper, args=(self._process_send_list,), daemon=True).start()

    def run_send_all_thread(self):
        if not self.is_busy:
            threading.Thread(target=self._task_wrapper, args=(self._process_send_all,), daemon=True).start()

    def _task_wrapper(self, target_func):
        """Locks the UI to prevent double-execution, runs the task, then unlocks."""
        self.is_busy = True
        try:
            target_func()
        except Exception as e:
            print(f"\n⚠ An unexpected background error occurred: {e}")
        finally:
            self.is_busy = False

    # ─── Core Logic ──────────────────────────────────────────────────

    def _ensure_session(self):
        if not self.session:
            print("\n⏳ Initializing browser, please wait...")
            self.session = SessionManager(headless=False)
            self.session.ensure_login()

    def _process_crawl(self):
        posts_limit = self.post_count_spinbox.get()
        target_channel = self.channel_var.get().strip()

        if not target_channel:
            print("⚠ Error: Channel URL cannot be empty.")
            return

        self._ensure_session()

        print(f"\n🚀 Starting crawl for {posts_limit} posts from channel:")
        print(f"🔗 {target_channel}")

        crawler = RubikaCrawler(
            session=self.session,
            channel_urls=[target_channel],
            max_posts=posts_limit,
            scroll_pause=2.0,
        )
        crawler.scroll_and_collect()

        self.update_crawl_stats_ui(crawler.stats)

        self.df = crawler.to_dataframe()

        if self.df.empty:
            print("⚠ No posts were collected.")
            return

        self.store.save(self.df)
        self._run_clustering()

    def run_load_data(self):
        if self.is_busy:
            return
        try:
            self.df = self.store.load()
            self._run_clustering()
        except FileNotFoundError:
            print("\n⚠ No data saved yet. Please start a new crawl first.")

    def _run_clustering(self):
        print("\n🤖 Clustering movies...")
        try:
            engine = ClusterEngine(n_clusters=3)
            self.df = engine.fit(self.df)
            self.store.save(self.df)

            summary = self.df.groupby("cluster_name")["imdb_score"].agg(["count", "mean"]).round(2)
            print("\n📊 Clustering Result:")
            print(summary.to_string())

            formatted_summary = f"Total Unique Movies Processed: {len(self.df)}\n\nBreakdown:\n"
            for index, row in summary.iterrows():
                formatted_summary += f"• {index.capitalize()}: {int(row['count'])} movies (Avg Score: {row['mean']})\n"
            self.update_cluster_stats_ui(formatted_summary)

            self.masterpieces = engine.get_masterpieces(self.df)
            print(f"\n✔ {len(self.masterpieces)} masterpiece movies are ready to be sent.")

            engine.plot_clusters(self.df)

        except Exception as e:
            print(f"⚠ Clustering Error: {e}")

    def _process_send_list(self):
        if not self.masterpieces:
            print("\n⚠ No masterpiece movies available to send. Crawl or load data first.")
            return

        raw_ids = self.ids_var.get()
        target_ids = [x.strip() for x in raw_ids.split(",") if x.strip()]

        if not target_ids:
            print("\n⚠ No IDs entered in the text box.")
            return

        self._ensure_session()
        broadcaster = Broadcaster(self.session, send_delay=3.0)
        broadcaster.send_to_list(target_ids, self.masterpieces)
        broadcaster.save_log()

        self._refresh_broadcast_stats()

    def _process_send_all(self):
        if not self.masterpieces:
            print("\n⚠ No masterpiece movies available to send.")
            return

        self._ensure_session()
        broadcaster = Broadcaster(self.session, send_delay=3.0)
        broadcaster.send_to_all_contacts(self.masterpieces)
        broadcaster.save_log()

        self._refresh_broadcast_stats()

    def on_closing(self):
        print("\nClosing browser and safely exiting program...")
        sys.stdout = sys.__stdout__

        if self.session:
            try:
                self.session.quit()
            except Exception:
                pass
        self.destroy()
