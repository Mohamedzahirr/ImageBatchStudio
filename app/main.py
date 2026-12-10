import customtkinter as ctk
from tkinter import filedialog, messagebox
from pathlib import Path
import threading
import queue
import os

from batch_parser import BatchParser, parse_image_names
from chatgpt_engine import ChatGPTAutomation, chrome_ready, app_data_dir


ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class ImageBatchStudio(ctk.CTk):
    BG = "#0B1020"
    SIDEBAR = "#0F172A"
    PANEL = "#141E33"
    PANEL_ALT = "#18243B"
    BORDER = "#263650"
    TEXT = "#F3F6FC"
    MUTED = "#91A0B8"
    BLUE = "#3B82F6"
    CYAN = "#22D3EE"
    GREEN = "#34D399"
    AMBER = "#FBBF24"
    RED = "#F87171"

    def __init__(self):
        super().__init__()
        self.title("Image Batch Studio")
        self.geometry("1380x900")
        self.minsize(1050, 720)
        self.configure(fg_color=self.BG)

        self.txt_path = None
        self.names_path = None
        self.output_dir = app_data_dir() / "output"
        self.tasks = []
        self.batch_configs = []
        self.batch_queue = queue.Queue()
        self.batch_running = False
        self.batch_thread = None
        self.completed_count = 0
        self.current_prompt = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.create_sidebar()
        self.create_main_area()
        self.refresh_dashboard()
        self.chrome_events = queue.Queue()
        self.chrome_opening = False
        self.after(200, self.poll_chrome_status)

    def panel(self, parent, **kwargs):
        return ctk.CTkFrame(
            parent, fg_color=self.PANEL, corner_radius=16,
            border_width=1, border_color=self.BORDER, **kwargs
        )

    def create_sidebar(self):
        self.sidebar = ctk.CTkFrame(
            self, width=225, corner_radius=0, fg_color=self.SIDEBAR
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(5, weight=1)

        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(28, 34))

        mark = ctk.CTkFrame(
            brand, width=42, height=42, corner_radius=12,
            fg_color="#12345A", border_width=1, border_color=self.CYAN
        )
        mark.pack(side="left")
        mark.pack_propagate(False)
        ctk.CTkLabel(
            mark, text="IB", text_color=self.CYAN,
            font=("Arial", 17, "bold")
        ).pack(expand=True)

        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left", padx=10)
        ctk.CTkLabel(
            brand_text, text="IMAGE BATCH",
            font=("Arial", 14, "bold"), text_color=self.TEXT
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand_text, text="STUDIO", font=("Arial", 11, "bold"),
            text_color=self.CYAN
        ).pack(anchor="w")

        ctk.CTkLabel(
            self.sidebar, text="WORKSPACE", text_color="#64748B",
            font=("Arial", 10, "bold")
        ).pack(anchor="w", padx=22, pady=(0, 10))

        self.nav_item("▦", "Batch Studio", active=True)
        self.nav_item("▤", "Prompt Library", active=False)
        self.nav_item("▧", "Generated Images", active=False)

        self.open_chrome_button = ctk.CTkButton(
            self.sidebar, text="OPEN CHATGPT", height=38,
            fg_color="#1D4ED8", command=self.open_chatgpt
        )
        self.open_chrome_button.pack(fill="x", padx=18, pady=(20, 6))
        self.chrome_status = ctk.CTkLabel(
            self.sidebar, text="Chrome : verification...",
            text_color=self.MUTED, font=("Arial", 10)
        )
        self.chrome_status.pack(anchor="w", padx=18)

        bottom = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=18, pady=20)
        ctk.CTkFrame(
            bottom, height=1, fg_color=self.BORDER
        ).pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(
            bottom, text="LOCAL AUTOMATION",
            text_color=self.GREEN, font=("Arial", 10, "bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            bottom, text="Chrome · Playwright · TXT",
            text_color=self.MUTED, font=("Arial", 10)
        ).pack(anchor="w", pady=(4, 0))

    def open_chatgpt(self):
        if self.batch_running or self.chrome_opening:
            return
        self.chrome_opening = True
        self.open_chrome_button.configure(state="disabled")
        self.chrome_status.configure(text="Ouverture de Chrome...", text_color=self.AMBER)

        def worker():
            engine = ChatGPTAutomation()
            try:
                engine.connect()
                self.chrome_events.put(None)
            except Exception as error:
                self.chrome_events.put(str(error))
            finally:
                engine.disconnect()

        threading.Thread(target=worker, daemon=True).start()

    def poll_chrome_status(self):
        try:
            result = self.chrome_events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.chrome_opening = False
            if result:
                messagebox.showerror("Chrome", result)
        busy = self.batch_running or self.chrome_opening
        self.open_chrome_button.configure(state="disabled" if busy else "normal")
        if not self.chrome_opening:
            ready = chrome_ready()
            self.chrome_status.configure(
                text="Chrome connecte : 9223" if ready else "Chrome deconnecte",
                text_color=self.GREEN if ready else self.MUTED
            )
        self.after(1000, self.poll_chrome_status)

    def nav_item(self, symbol, label, active=False):
        frame = ctk.CTkFrame(
            self.sidebar,
            fg_color="#172943" if active else "transparent",
            corner_radius=10
        )
        frame.pack(fill="x", padx=12, pady=3)
        color = self.CYAN if active else self.MUTED
        ctk.CTkLabel(
            frame, text=symbol, width=35, text_color=color,
            font=("Arial", 17, "bold")
        ).pack(side="left", padx=(8, 2), pady=11)
        ctk.CTkLabel(
            frame, text=label, text_color=self.TEXT if active else self.MUTED,
            font=("Arial", 12, "bold" if active else "normal")
        ).pack(side="left", pady=11)

    def create_main_area(self):
        self.main = ctk.CTkFrame(self, fg_color="transparent")
        self.main.grid(row=0, column=1, sticky="nsew", padx=28, pady=22)
        self.main.grid_columnconfigure(0, weight=1)
        self.main.grid_rowconfigure(4, weight=1)

        top = ctk.CTkFrame(self.main, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        top.grid_columnconfigure(0, weight=1)

        title_group = ctk.CTkFrame(top, fg_color="transparent")
        title_group.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            title_group, text="Batch Studio",
            font=("Arial", 27, "bold"), text_color=self.TEXT
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_group, text="Automatise tes générations d’images depuis un fichier TXT.",
            font=("Arial", 12), text_color=self.MUTED
        ).pack(anchor="w", pady=(4, 0))

        self.connection_badge = ctk.CTkLabel(
            top, text="●  PRÊT À CONFIGURER",
            text_color=self.CYAN, fg_color="#102A40",
            corner_radius=20, padx=14, pady=8,
            font=("Arial", 10, "bold")
        )
        self.connection_badge.grid(row=0, column=1, sticky="e")

        self.create_stats()
        self.create_configuration()
        self.create_batch_header()
        self.create_preview()
        self.create_bottom_bar()

    def create_stats(self):
        row = ctk.CTkFrame(self.main, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        for i in range(4):
            row.grid_columnconfigure(i, weight=1)

        self.stat_values = {}
        definitions = [
            ("PROMPTS", "0", self.CYAN),
            ("COMPLETED", "0", self.GREEN),
            ("PENDING", "0", self.AMBER),
            ("ERRORS", "0", self.RED),
        ]
        for i, (name, value, color) in enumerate(definitions):
            card = self.panel(row)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
            ctk.CTkLabel(
                card, text=name, text_color=self.MUTED,
                font=("Arial", 10, "bold")
            ).pack(anchor="w", padx=16, pady=(13, 2))
            val = ctk.CTkLabel(
                card, text=value, text_color=color,
                font=("Arial", 25, "bold")
            )
            val.pack(anchor="w", padx=16, pady=(0, 12))
            self.stat_values[name] = val

    def create_configuration(self):
        card = self.panel(self.main)
        card.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card, text="PROJECT CONFIGURATION",
            text_color=self.TEXT, font=("Arial", 13, "bold")
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=18, pady=(15, 10))

        ctk.CTkLabel(
            card, text="PROMPTS TXT", text_color=self.MUTED,
            font=("Arial", 10, "bold"), width=115, anchor="w"
        ).grid(row=1, column=0, padx=(18, 8), pady=7, sticky="w")
        self.txt_label = ctk.CTkLabel(
            card, text="Aucun fichier sélectionné",
            text_color=self.MUTED, anchor="w"
        )
        self.txt_label.grid(row=1, column=1, sticky="ew", padx=8, pady=7)
        self.txt_button = ctk.CTkButton(
            card, text="Choisir le TXT", width=145, height=34,
            fg_color="#1D4ED8", hover_color="#1E40AF",
            command=self.choose_txt
        )
        self.txt_button.grid(row=1, column=2, padx=18, pady=7)

        ctk.CTkLabel(
            card, text="IMAGE NAMES TXT (OPTIONAL)", text_color=self.MUTED,
            font=("Arial", 10, "bold"), width=175, anchor="w"
        ).grid(row=2, column=0, padx=(18, 8), pady=7, sticky="w")
        self.names_label = ctk.CTkLabel(
            card, text="Aucun fichier sélectionné · noms automatiques",
            text_color=self.MUTED, anchor="w"
        )
        self.names_label.grid(row=2, column=1, sticky="ew", padx=8, pady=7)
        self.names_button = ctk.CTkButton(
            card, text="Choisir les noms", width=145, height=34,
            fg_color=self.PANEL_ALT, hover_color="#263B5B",
            border_width=1, border_color=self.BORDER,
            command=self.choose_names
        )
        self.names_button.grid(row=2, column=2, padx=18, pady=7)

        ctk.CTkLabel(
            card, text="OUTPUT FOLDER", text_color=self.MUTED,
            font=("Arial", 10, "bold"), width=115, anchor="w"
        ).grid(row=3, column=0, padx=(18, 8), pady=(7, 16), sticky="w")
        self.output_label = ctk.CTkLabel(
            card, text=str(self.output_dir),
            text_color=self.MUTED, anchor="w"
        )
        self.output_label.grid(row=3, column=1, sticky="ew", padx=8, pady=(7, 16))
        self.output_button = ctk.CTkButton(
            card, text="Choisir dossier", width=145, height=34,
            fg_color=self.PANEL_ALT, hover_color="#263B5B",
            border_width=1, border_color=self.BORDER,
            command=self.choose_output
        )
        self.output_button.grid(row=3, column=2, padx=18, pady=(7, 16))

        self.add_batch_button = ctk.CTkButton(
            card, text="+  ADD CURRENT BATCH TO QUEUE",
            height=36, fg_color="#0F766E", hover_color="#115E59",
            font=("Arial", 11, "bold"), command=self.add_batch_to_queue
        )
        self.add_batch_button.grid(
            row=4, column=0, columnspan=3, sticky="ew",
            padx=18, pady=(0, 14)
        )
        self.queue_summary = ctk.CTkLabel(
            card, text="QUEUE: 0 BATCHES",
            text_color=self.CYAN, font=("Arial", 10, "bold")
        )
        self.queue_summary.grid(
            row=5, column=0, columnspan=3, sticky="w",
            padx=18, pady=(0, 13)
        )


        self.clear_batch_button = ctk.CTkButton(
            card,
            text="CLEAR BATCH QUEUE",
            height=36,
            fg_color="#991B1B",
            hover_color="#7F1D1D",
            font=("Arial", 11, "bold"),
            command=self.clear_batch_queue
        )
        self.clear_batch_button.grid(
            row=6, column=0, columnspan=3,
            sticky="ew", padx=18, pady=(0, 14)
        )

    def clear_batch_queue(self):
        if self.batch_running:
            messagebox.showwarning(
                "Batch en cours",
                "Attends la fin du traitement."
            )
            return

        if not messagebox.askyesno(
            "Vider la file",
            "Vider tous les batches de la file ?"
        ):
            return

        self.batch_configs.clear()
        self.batch_queue = queue.Queue()
        self.tasks = []
        self.txt_path = None
        self.names_path = None
        self.completed_count = 0
        self.current_prompt = None

        self.txt_label.configure(
            text="Aucun fichier selectionne",
            text_color=self.MUTED
        )
        self.names_label.configure(
            text="Noms automatiques",
            text_color=self.MUTED
        )
        self.queue_summary.configure(
            text="QUEUE: 0 BATCHES"
        )
        self.progress.set(0)
        self.progress_label.configure(text="0%")
        self.refresh_preview()
        self.refresh_dashboard()
        self.update_status()

    def create_batch_header(self):
        bar = ctk.CTkFrame(self.main, fg_color="transparent")
        bar.grid(row=3, column=0, sticky="ew", pady=(0, 9))
        bar.grid_columnconfigure(0, weight=1)
        self.preview_title = ctk.CTkLabel(
            bar, text="BATCH QUEUE  ·  0 PROMPTS",
            text_color=self.TEXT, font=("Arial", 13, "bold")
        )
        self.preview_title.grid(row=0, column=0, sticky="w")
        self.validation_label = ctk.CTkLabel(
            bar, text="En attente du fichier TXT",
            text_color=self.MUTED, font=("Arial", 10)
        )
        self.validation_label.grid(row=0, column=1, sticky="e")

    def create_preview(self):
        self.preview_shell = self.panel(self.main)
        self.preview_shell.grid(row=4, column=0, sticky="nsew")
        self.preview_shell.grid_rowconfigure(0, weight=1)
        self.preview_shell.grid_columnconfigure(0, weight=1)

        self.preview = ctk.CTkScrollableFrame(
            self.preview_shell, fg_color="transparent",
            scrollbar_button_color="#334766",
            scrollbar_button_hover_color=self.BLUE
        )
        self.preview.grid(row=0, column=0, sticky="nsew", padx=9, pady=9)
        self.preview.grid_columnconfigure(0, weight=1)
        self.show_empty_state()

    def show_empty_state(self):
        for widget in self.preview.winfo_children():
            widget.destroy()
        empty = ctk.CTkFrame(self.preview, fg_color="transparent")
        empty.pack(expand=True, fill="both", pady=65)
        ctk.CTkLabel(
            empty, text="▤", text_color="#355274",
            font=("Arial", 42)
        ).pack()
        ctk.CTkLabel(
            empty, text="Aucun batch chargé",
            text_color=self.TEXT, font=("Arial", 17, "bold")
        ).pack(pady=(12, 5))
        ctk.CTkLabel(
            empty, text="Choisis ton fichier TXT pour afficher les prompts et leurs références.",
            text_color=self.MUTED, font=("Arial", 11)
        ).pack()

    def create_bottom_bar(self):
        footer = ctk.CTkFrame(self.main, fg_color="transparent")
        footer.grid(row=5, column=0, sticky="ew", pady=(15, 0))
        footer.grid_columnconfigure(0, weight=1)

        status_group = ctk.CTkFrame(footer, fg_color="transparent")
        status_group.grid(row=0, column=0, sticky="ew")
        self.status_dot = ctk.CTkLabel(
            status_group, text="●", text_color=self.MUTED,
            font=("Arial", 12)
        )
        self.status_dot.pack(side="left")
        self.status = ctk.CTkLabel(
            status_group, text="En attente de configuration",
            text_color=self.MUTED, font=("Arial", 11)
        )
        self.status.pack(side="left", padx=7)

        self.progress_label = ctk.CTkLabel(
            footer, text="0%", text_color=self.MUTED,
            font=("Arial", 10, "bold"), width=42
        )
        self.progress_label.grid(row=0, column=1, padx=(8, 12))
        self.start_button = ctk.CTkButton(
            footer, text="▶  START BATCH", width=175, height=42,
            corner_radius=10, fg_color=self.BLUE,
            hover_color="#2563EB", state="disabled",
            font=("Arial", 12, "bold"), command=self.start_batch
        )
        self.start_button.grid(row=0, column=2)

        self.progress = ctk.CTkProgressBar(
            footer, height=5, progress_color=self.CYAN,
            fg_color="#1D2B42"
        )
        self.progress.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        self.progress.set(0)

    def choose_txt(self):
        if self.batch_running:
            return
        path = filedialog.askopenfilename(
            title="Choisir le fichier prompts",
            filetypes=[("Fichiers texte", "*.txt")]
        )
        if not path:
            return
        self.txt_path = Path(path)
        self.txt_label.configure(text=self.txt_path.name, text_color=self.TEXT)
        try:
            self.parse_prompts()
            self.refresh_preview()
        except Exception as error:
            self.tasks = []
            self.refresh_preview()
            messagebox.showerror("Erreur TXT", str(error))

    def choose_names(self):
        if self.batch_running:
            return
        path = filedialog.askopenfilename(
            title="Choisir le fichier Image Names (optionnel)",
            filetypes=[("Fichiers texte", "*.txt")]
        )
        if not path:
            return
        self.names_path = Path(path).resolve()
        self.names_label.configure(text=self.names_path.name, text_color=self.TEXT)
        try:
            self.apply_image_names()
            self.refresh_preview()
        except Exception as error:
            self.names_path = None
            self.names_label.configure(
                text="Aucun fichier sélectionné · noms automatiques",
                text_color=self.MUTED
            )
            self.apply_image_names()
            self.refresh_preview()
            messagebox.showerror("Erreur Image Names TXT", str(error))

    def apply_image_names(self):
        for task in self.tasks:
            task.pop("output_name", None)
        if self.names_path and self.tasks:
            mapping = parse_image_names(self.names_path, self.tasks)
            for task in self.tasks:
                if task["number"] in mapping:
                    task["output_name"] = mapping[task["number"]]

    def choose_output(self):
        if self.batch_running:
            return
        path = filedialog.askdirectory(title="Choisir le dossier de sortie")
        if path:
            self.output_dir = Path(path).resolve()
            self.output_label.configure(text=str(self.output_dir), text_color=self.TEXT)

    def parse_prompts(self):
        parser = BatchParser(self.txt_path)
        self.tasks = parser.parse()
        for task in self.tasks:
            task["errors"] = []
        self.apply_image_names()

    def validate_tasks(self):
        if not self.tasks or not self.txt_path:
            return
        for task in self.tasks:
            task["errors"] = []
        parser = BatchParser(self.txt_path)
        parser.tasks = self.tasks
        try:
            parser.validate()
        except Exception as error:
            self.tasks[0]["errors"].append(str(error))

    def refresh_preview(self):
        for widget in self.preview.winfo_children():
            widget.destroy()
        if not self.tasks:
            self.show_empty_state()
            self.preview_title.configure(text="BATCH QUEUE  ·  0 PROMPTS")
            self.validation_label.configure(text="En attente du fichier TXT")
            self.refresh_dashboard()
            self.update_status()
            return

        self.validate_tasks()
        for index, task in enumerate(self.tasks):
            self.create_task_card(task, index)
        self.preview_title.configure(
            text=f"BATCH QUEUE  ·  {len(self.tasks)} PROMPTS"
        )
        self.refresh_dashboard()
        self.update_status()

    def create_task_card(self, task, index):
        card = ctk.CTkFrame(
            self.preview, fg_color=self.PANEL_ALT,
            corner_radius=12, border_width=1, border_color=self.BORDER
        )
        card.pack(fill="x", padx=5, pady=5)
        card.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=13, pady=(11, 5))
        top.grid_columnconfigure(1, weight=1)

        number = ctk.CTkLabel(
            top, text=f"{index + 1:02d}",
            width=34, height=30, corner_radius=8,
            fg_color="#12345A", text_color=self.CYAN,
            font=("Arial", 11, "bold")
        )
        number.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 10))
        ctk.CTkLabel(
            top, text=f"PROMPT {task['number']:03d}",
            text_color=self.TEXT, font=("Arial", 12, "bold")
        ).grid(row=0, column=1, sticky="w")
        if task.get("output_name"):
            ctk.CTkLabel(
                top, text=f"→ {task['output_name']}",
                text_color=self.CYAN, font=("Arial", 10)
            ).grid(row=1, column=1, sticky="w")

        refs = task.get("references", [])
        if task["errors"]:
            status_text, status_color = "● ERROR", self.RED
        elif refs:
            status_text, status_color = f"● {len(refs)} REFERENCE(S)", self.GREEN
        else:
            status_text, status_color = "● NO REFERENCE", self.MUTED

        ctk.CTkLabel(
            top, text=status_text, text_color=status_color,
            font=("Arial", 9, "bold")
        ).grid(row=0, column=2, sticky="e")

        ref_texts = []
        for ref in refs:
            if ref["type"] == "file":
                ref_texts.append(f"FILE  ·  {ref['path']}")
            else:
                ref_texts.append(f"GENERATED  ·  PROMPT {ref['number']:03d}")
        ref_line = "   |   ".join(ref_texts) if ref_texts else "Aucune référence"

        ctk.CTkLabel(
            card, text=ref_line, text_color=self.MUTED,
            anchor="w", justify="left", wraplength=950,
            font=("Arial", 10)
        ).grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 7))

        prompt_box = ctk.CTkTextbox(
            card, height=68, corner_radius=8,
            fg_color="#101A2D", border_width=0,
            text_color="#C9D5E6", font=("Consolas", 10)
        )
        prompt_box.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 12))
        prompt_box.insert("1.0", task["prompt"])
        prompt_box.configure(state="disabled")

    def refresh_dashboard(self):
        total = (sum(len(batch["tasks"]) for batch in self.batch_configs)
                 if self.batch_configs else len(self.tasks))
        completed = self.completed_count
        pending = max(total - completed, 0)
        self.stat_values["PROMPTS"].configure(text=str(total))
        self.stat_values["COMPLETED"].configure(text=str(completed))
        self.stat_values["PENDING"].configure(text=str(pending))
        self.stat_values["ERRORS"].configure(text="0")

    def update_status(self):
        if not self.tasks:
            queued = len(self.batch_configs)
            if queued:
                self.status.configure(
                    text=f"{queued} batch(s) dans la file · prêts à démarrer",
                    text_color=self.GREEN
                )
                self.status_dot.configure(text_color=self.GREEN)
                self.validation_label.configure(text="File prête")
                self.start_button.configure(state="normal" if not self.batch_running else "disabled")
            else:
                self.status.configure(text="En attente de configuration", text_color=self.MUTED)
                self.status_dot.configure(text_color=self.MUTED)
                self.validation_label.configure(text="En attente du fichier TXT")
                self.start_button.configure(state="disabled")
            return
        errors = sum(len(task["errors"]) for task in self.tasks)
        if errors:
            text = f"{len(self.tasks)} prompts · {errors} erreur(s) à corriger"
            color = self.RED
            self.start_button.configure(state="disabled")
            self.validation_label.configure(text="Validation échouée", text_color=self.RED)
        else:
            text = f"{len(self.tasks)} prompts validés · prêts à être générés"
            color = self.GREEN
            self.start_button.configure(state="normal" if not self.batch_running else "disabled")
            self.validation_label.configure(text="Tous les prompts sont valides", text_color=self.GREEN)
        self.status.configure(text=text, text_color=color)
        self.status_dot.configure(text_color=color)

    def add_batch_to_queue(self):
        if self.batch_running:
            return
        self.validate_tasks()
        if not self.txt_path or not self.tasks:
            messagebox.showwarning(
                "Prompts manquants",
                "Choisis et valide un fichier Prompts TXT avant d'ajouter un batch."
            )
            return
        if any(task.get("errors") for task in self.tasks):
            messagebox.showwarning(
                "Validation échouée",
                "Corrige les erreurs du fichier Prompts avant de l'ajouter."
            )
            return
        if not self.output_dir:
            messagebox.showwarning("Output Folder manquant", "Choisis un dossier de sortie.")
            return

        names = [task.get("output_name") or f"scene_{task['number']:03d}.png"
                 for task in self.tasks]
        if len({name.casefold() for name in names}) != len(names):
            messagebox.showerror("Noms dupliqués", "Deux prompts utilisent le même nom de sortie.")
            return

        self.batch_configs.append({
            "label": self.txt_path.stem,
            "txt_path": str(self.txt_path),
            "names_path": str(self.names_path) if self.names_path else None,
            "output_dir": str(self.output_dir),
            "tasks": [{
                "number": task["number"],
                "prompt": task["prompt"],
                "references": list(task.get("references", [])),
                "output_name": task.get("output_name")
            } for task in self.tasks]
        })
        self.queue_summary.configure(
            text=f"QUEUE: {len(self.batch_configs)} BATCH(ES) · "
                 f"{sum(len(b['tasks']) for b in self.batch_configs)} PROMPTS"
        )
        self.start_button.configure(state="normal")
        self.status.configure(
            text=f"Batch « {self.txt_path.stem} » ajouté à la file.",
            text_color=self.GREEN
        )
        self.status_dot.configure(text_color=self.GREEN)
        messagebox.showinfo(
            "Batch ajouté",
            f"{self.txt_path.stem} ajouté à la file.\n"
            f"{len(self.tasks)} prompts · {self.output_dir}"
        )

        # Keep the current files visible; select another set to add the next batch.
        self.txt_path = None
        self.names_path = None
        self.tasks = []
        self.txt_label.configure(text="Aucun fichier sélectionné", text_color=self.MUTED)
        self.names_label.configure(
            text="Aucun fichier sélectionné · noms automatiques",
            text_color=self.MUTED
        )
        self.show_empty_state()
        self.preview_title.configure(text="BATCH QUEUE")
        self.validation_label.configure(text="Choisis les fichiers du prochain batch")
        self.refresh_dashboard()

    def choose_existing_policy(self, existing):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Fichiers déjà présents")
        dialog.geometry("620x390")
        dialog.transient(self)
        result = [None]
        def choose(value):
            if value == "overwrite" and not messagebox.askyesno(
                "Confirmer le remplacement",
                "Remplacer les images existantes après chaque nouveau téléchargement réussi ?",
                parent=dialog
            ):
                return
            result[0] = value
            dialog.destroy()
        ctk.CTkLabel(dialog, text=f"{len(existing)} fichier(s) existent déjà.",
                     font=("Arial", 18, "bold")).pack(pady=(18, 8))
        details = ctk.CTkTextbox(dialog, height=100)
        details.pack(fill="x", padx=20, pady=8)
        details.insert("1.0", "\n".join(str(p) for p in existing[:8]))
        details.configure(state="disabled")
        for label, value, color in [
            ("SKIP EXISTING — Générer uniquement les images manquantes", "skip", "#0F766E"),
            ("OVERWRITE — Régénérer et remplacer", "overwrite", "#991B1B"),
            ("CANCEL — Annuler", None, "#334155")
        ]:
            ctk.CTkButton(dialog, text=label, fg_color=color,
                          command=lambda v=value: choose(v)).pack(fill="x", padx=20, pady=5)
        dialog.protocol("WM_DELETE_WINDOW", lambda: choose(None))
        dialog.grab_set()
        self.wait_window(dialog)
        return result[0]

    def start_batch(self):
        if self.chrome_opening:
            messagebox.showinfo("Chrome", "Attends la fin de la connexion Chrome.")
            return
        if self.batch_running:
            return

        # Allow starting the currently loaded batch directly as a convenience.
        if self.txt_path and self.tasks:
            self.add_batch_to_queue()
            if self.tasks:
                return
        if not self.batch_configs:
            messagebox.showwarning(
                "Queue vide",
                "Ajoute au moins un batch avec « ADD CURRENT BATCH TO QUEUE »."
            )
            return

        total_prompts = sum(len(batch["tasks"]) for batch in self.batch_configs)
        output_pairs = set()
        existing = []
        for batch in self.batch_configs:
            out_dir = Path(batch["output_dir"])
            for task in batch["tasks"]:
                filename = task.get("output_name") or f"scene_{task['number']:03d}.png"
                destination = (out_dir / filename).resolve()
                key = str(destination).casefold()
                if key in output_pairs:
                    messagebox.showwarning(
                        "Sortie dupliquée",
                        f"Deux prompts ciblent le même fichier : {destination}"
                    )
                    return
                output_pairs.add(key)
                if destination.exists():
                    existing.append(destination)

        policy = "error"
        if existing:
            policy = self.choose_existing_policy(existing)
            if policy is None:
                return

        self.completed_count = 0
        self.current_prompt = None
        self.batch_running = True
        self.progress.set(0)
        self.progress_label.configure(text="0%")
        self.start_button.configure(state="disabled", text="QUEUE EN COURS…")
        self.txt_button.configure(state="disabled")
        self.output_button.configure(state="disabled")
        self.names_button.configure(state="disabled")
        self.add_batch_button.configure(state="disabled")
        self.clear_batch_button.configure(state="disabled")
        self.connection_badge.configure(
            text="●  TRAITEMENT EN COURS", text_color=self.AMBER,
            fg_color="#382B12"
        )
        self.status.configure(
            text=f"File de {len(self.batch_configs)} batch(s) · connexion à ChatGPT…",
            text_color=self.CYAN
        )
        self.status_dot.configure(text_color=self.CYAN)

        queue_snapshot = [{
            "label": batch["label"],
            "output_dir": batch["output_dir"],
            "tasks": batch["tasks"]
        } for batch in self.batch_configs]

        self.batch_thread = threading.Thread(
            target=self.run_batch_worker,
            args=(queue_snapshot, policy),
            daemon=True
        )
        self.batch_thread.start()
        self.after(200, self.process_batch_events)

    def run_batch_worker(self, batches, policy="error"):
        engine = ChatGPTAutomation()
        try:
            connected = False
            skipped = 0
            total = sum(len(batch["tasks"]) for batch in batches)
            global_index = 0
            for batch_index, batch in enumerate(batches, start=1):
                # GENERATED references are local to each TXT batch.
                engine.generated_files = {}
                output_dir = Path(batch["output_dir"])
                self.batch_queue.put((
                    "batch_start", batch_index, len(batches), batch["label"]
                ))
                for task in batch["tasks"]:
                    global_index += 1
                    number = task["number"]
                    self.batch_queue.put((
                        "task_start", global_index, total, number,
                        batch_index, len(batches), batch["label"]
                    ))
                    filename = task.get("output_name") or f"scene_{number:03d}.png"
                    destination = (output_dir / filename).resolve()
                    if policy == "skip" and destination.exists():
                        if not destination.is_file() or destination.stat().st_size == 0:
                            raise RuntimeError(f"Fichier existant invalide : {destination}")
                        from PIL import Image
                        with Image.open(destination) as image:
                            image.verify()
                        engine.generated_files[number] = destination
                        result = destination
                        skipped += 1
                        event_kind = "task_skipped"
                    else:
                        if not connected:
                            engine.connect()
                            connected = True
                            self.batch_queue.put(("connected", "Connexion à ChatGPT réussie."))
                        result = engine.run_task(task, output_dir, overwrite=(policy == "overwrite"))
                        event_kind = "task_done"
                    self.batch_queue.put((
                        event_kind, global_index, total, number, str(result),
                        batch_index, len(batches), batch["label"]
                    ))
            self.batch_queue.put(("done", f"{len(batches)} batch(s) terminé(s) · {total - skipped} générés · {skipped} existants conservés."))
        except Exception as error:
            self.batch_queue.put(("error", str(error)))
        finally:
            engine.disconnect()

    def finish_batch_ui(self):
        self.batch_running = False
        self.txt_button.configure(state="normal")
        self.output_button.configure(state="normal")
        self.names_button.configure(state="normal")
        self.add_batch_button.configure(state="normal")
        self.clear_batch_button.configure(state="normal")
        self.start_button.configure(state="normal", text="▶  START BATCH")
        self.connection_badge.configure(
            text="●  SESSION TERMINÉE", text_color=self.GREEN,
            fg_color="#103326"
        )

    def process_batch_events(self):
        try:
            while True:
                event = self.batch_queue.get_nowait()
                kind = event[0]
                if kind == "connected":
                    self.status.configure(text=event[1], text_color=self.GREEN)
                    self.status_dot.configure(text_color=self.GREEN)
                elif kind == "batch_start":
                    _, batch_index, batch_total, label = event
                    self.status.configure(
                        text=f"BATCH {batch_index}/{batch_total} · {label}",
                        text_color=self.CYAN
                    )
                elif kind == "task_start":
                    _, index, total, number, batch_index, batch_total, label = event
                    self.current_prompt = number
                    self.status.configure(
                        text=f"{label} · PROMPT {number:03d} ({index}/{total})",
                        text_color=self.CYAN
                    )
                elif kind in ("task_done", "task_skipped"):
                    _, index, total, number, path, batch_index, batch_total, label = event
                    self.completed_count = index
                    fraction = index / total if total else 0
                    self.progress.set(fraction)
                    self.progress_label.configure(text=f"{round(fraction * 100)}%")
                    self.stat_values["COMPLETED"].configure(text=str(index))
                    self.stat_values["PENDING"].configure(text=str(total - index))
                    self.status.configure(
                        text=f"PROMPT {number:03d} {'conservé' if kind == 'task_skipped' else 'téléchargé'} · {Path(path).name}",
                        text_color=self.GREEN
                    )
                elif kind == "done":
                    self.batch_configs.clear()
                    self.current_prompt = None
                    self.queue_summary.configure(text="QUEUE: 0 BATCHES")
                    self.finish_batch_ui()
                    self.update_status()
                    self.progress.set(1)
                    self.progress_label.configure(text="100%")
                    self.status.configure(text=event[1], text_color=self.GREEN)
                    self.status_dot.configure(text_color=self.GREEN)
                    messagebox.showinfo("Batch terminé", event[1])
                    return
                elif kind == "error":
                    self.finish_batch_ui()
                    self.stat_values["ERRORS"].configure(text="1")
                    self.connection_badge.configure(
                        text="●  ERREUR", text_color=self.RED,
                        fg_color="#3A1D28"
                    )
                    self.status.configure(
                        text="Batch arrêté · une erreur a interrompu le traitement",
                        text_color=self.RED
                    )
                    messagebox.showerror(
                        "Erreur pendant le Batch",
                        event[1] + "\n\nLe traitement est arrêté pour éviter de mélanger les images."
                    )
                    return
        except queue.Empty:
            pass
        if self.batch_running:
            self.after(200, self.process_batch_events)


if __name__ == "__main__":
    app = ImageBatchStudio()
    app.mainloop()
