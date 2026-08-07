import csv
import hashlib
import json
import os
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from queue import Empty, Queue
from tkinter import BOTH, END, LEFT, RIGHT, StringVar, Tk, filedialog, messagebox
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

MODRINTH_API_BASE = "https://api.modrinth.com/v2"
REQUEST_TIMEOUT_SECONDS = 30


@dataclass
class AuditRow:
    file: str
    sha1: str
    modrinth_project_id: str
    modrinth_slug: str
    modrinth_title: str
    client_side: str
    server_side: str
    decision: str
    reason: str


class ModrinthServerFilter:
    def __init__(self, logger):
        self.logger = logger
        self._project_cache = {}

    @staticmethod
    def _sha1_file(file_path: str) -> str:
        digest = hashlib.sha1()
        with open(file_path, "rb") as file_handle:
            while True:
                chunk = file_handle.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _http_json(url: str) -> dict:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return json.load(response)

    def _get_project(self, project_id: str):
        if not project_id:
            return None
        if project_id in self._project_cache:
            return self._project_cache[project_id]

        project_url = f"{MODRINTH_API_BASE}/project/{urllib.parse.quote(project_id)}"
        try:
            project = self._http_json(project_url)
        except Exception as error:
            self.logger(f"Failed to fetch project {project_id}: {error}")
            self._project_cache[project_id] = None
            return None

        self._project_cache[project_id] = project
        return project

    def run(self, mods_folder: str, output_root: str):
        mods_folder = os.path.abspath(mods_folder)
        output_root = os.path.abspath(output_root)

        output_mods = os.path.join(output_root, "mods")
        os.makedirs(output_mods, exist_ok=True)

        for existing in os.listdir(output_mods):
            if existing.lower().endswith(".jar"):
                os.remove(os.path.join(output_mods, existing))

        jar_files = sorted(
            [name for name in os.listdir(mods_folder) if name.lower().endswith(".jar")],
            key=str.lower,
        )

        if not jar_files:
            raise RuntimeError("No .jar files found in the selected mods folder.")

        self.logger(f"Checking {len(jar_files)} mods...")
        rows = []
        included = 0
        excluded = 0

        for index, jar_name in enumerate(jar_files, start=1):
            jar_path = os.path.join(mods_folder, jar_name)
            file_sha1 = self._sha1_file(jar_path)

            version_url = f"{MODRINTH_API_BASE}/version_file/{file_sha1}?algorithm=sha1"

            project_id = ""
            project_slug = ""
            project_title = ""
            client_side = ""
            server_side = ""
            decision = "exclude"
            reason = ""

            try:
                version = self._http_json(version_url)
                project_id = version.get("project_id", "")
                project = self._get_project(project_id)

                if project is None:
                    reason = "project lookup failed"
                    excluded += 1
                else:
                    project_slug = project.get("slug", "")
                    project_title = project.get("title", "")
                    client_side = project.get("client_side", "")
                    server_side = project.get("server_side", "")

                    include = server_side in ("required", "optional") or "server" in server_side.lower()
                    if include:
                        decision = "include"
                        reason = f"modrinth server_side={server_side}"
                        shutil.copy2(jar_path, os.path.join(output_mods, jar_name))
                        included += 1
                    else:
                        reason = f"modrinth server_side={server_side or 'unsupported'}"
                        excluded += 1

            except urllib.error.HTTPError as http_error:
                if http_error.code == 404:
                    reason = "version not found on Modrinth"
                else:
                    reason = f"http error {http_error.code}"
                excluded += 1
            except Exception as error:
                reason = f"lookup error: {error}"
                excluded += 1

            rows.append(
                AuditRow(
                    file=jar_name,
                    sha1=file_sha1,
                    modrinth_project_id=project_id,
                    modrinth_slug=project_slug,
                    modrinth_title=project_title,
                    client_side=client_side,
                    server_side=server_side,
                    decision=decision,
                    reason=reason,
                )
            )

            if index % 10 == 0 or index == len(jar_files):
                self.logger(f"Processed {index}/{len(jar_files)}")
                time.sleep(0.1)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        audit_csv = os.path.join(output_root, "modrinth-server-audit.csv")
        report_txt = os.path.join(output_root, "server-modpack-report.txt")

        with open(audit_csv, "w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=[
                    "file",
                    "sha1",
                    "modrinth_project_id",
                    "modrinth_slug",
                    "modrinth_title",
                    "client_side",
                    "server_side",
                    "decision",
                    "reason",
                ],
            )
            writer.writeheader()
            for row in rows:
                writer.writerow(row.__dict__)

        with open(report_txt, "w", encoding="utf-8") as text_file:
            text_file.write(f"Generated: {timestamp}\n")
            text_file.write(
                "Rule: include mod when Modrinth supported environments include server "
                "(server_side required/optional).\n\n"
            )
            text_file.write(f"Total checked: {len(rows)}\n")
            text_file.write(f"Included: {included}\n")
            text_file.write(f"Excluded: {excluded}\n\n")

            text_file.write("Included mods:\n")
            for row in rows:
                if row.decision == "include":
                    text_file.write(f"+ {row.file} | {row.reason} | {row.modrinth_title}\n")

            text_file.write("\nExcluded mods:\n")
            for row in rows:
                if row.decision != "include":
                    text_file.write(f"- {row.file} | {row.reason} | {row.modrinth_title}\n")

        return len(rows), included, excluded, audit_csv, report_txt


class App:
    def __init__(self, root: Tk):
        self.root = root
        self.root.title("Modrinth Server Mod Filter")
        self.root.geometry("860x540")

        self._log_queue = Queue()
        self._worker = None

        cwd_mods = os.path.join(os.getcwd(), "mods")
        default_mods = cwd_mods if os.path.isdir(cwd_mods) else ""

        self.mods_folder_var = StringVar(value=default_mods)
        self.output_folder_var = StringVar(value="")
        self.status_var = StringVar(value="Ready")

        frame = ttk.Frame(root, padding=12)
        frame.pack(fill=BOTH, expand=True)

        mods_row = ttk.Frame(frame)
        mods_row.pack(fill="x", pady=(0, 10))
        ttk.Label(mods_row, text="Mods folder:").pack(side=LEFT)
        ttk.Entry(mods_row, textvariable=self.mods_folder_var).pack(side=LEFT, fill="x", expand=True, padx=8)
        ttk.Button(mods_row, text="Browse", command=self.pick_mods_folder).pack(side=RIGHT)

        output_row = ttk.Frame(frame)
        output_row.pack(fill="x", pady=(0, 10))
        ttk.Label(output_row, text="Output folder (optional):").pack(side=LEFT)
        ttk.Entry(output_row, textvariable=self.output_folder_var).pack(side=LEFT, fill="x", expand=True, padx=8)
        ttk.Button(output_row, text="Browse", command=self.pick_output_folder).pack(side=RIGHT)

        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(0, 10))
        self.start_button = ttk.Button(actions, text="Start filtering", command=self.start)
        self.start_button.pack(side=LEFT)
        ttk.Label(actions, textvariable=self.status_var).pack(side=LEFT, padx=12)

        self.log_box = ScrolledText(frame, wrap="word", height=22)
        self.log_box.pack(fill=BOTH, expand=True)
        self.log_box.configure(state="disabled")

        self.root.after(120, self.poll_logs)

    def pick_mods_folder(self):
        selected = filedialog.askdirectory(title="Select folder containing mod JAR files")
        if selected:
            self.mods_folder_var.set(selected)

    def pick_output_folder(self):
        selected = filedialog.askdirectory(title="Select output folder for filtered server mods")
        if selected:
            self.output_folder_var.set(selected)

    def append_log(self, message: str):
        self.log_box.configure(state="normal")
        self.log_box.insert(END, f"{message}\n")
        self.log_box.see(END)
        self.log_box.configure(state="disabled")

    def queue_log(self, message: str):
        self._log_queue.put(message)

    def poll_logs(self):
        try:
            while True:
                message = self._log_queue.get_nowait()
                self.append_log(message)
        except Empty:
            pass

        self.root.after(120, self.poll_logs)

    def start(self):
        if self._worker and self._worker.is_alive():
            messagebox.showinfo("Processing", "Filtering is already running.")
            return

        mods_folder = self.mods_folder_var.get().strip()
        if not mods_folder:
            messagebox.showerror("Missing folder", "Please select a mods folder.")
            return
        if not os.path.isdir(mods_folder):
            messagebox.showerror("Invalid folder", "Selected mods folder does not exist.")
            return

        output_folder = self.output_folder_var.get().strip()
        if not output_folder:
            output_folder = os.path.join(os.path.dirname(mods_folder), "server-side-modpack")
            self.output_folder_var.set(output_folder)

        self.start_button.configure(state="disabled")
        self.status_var.set("Running...")
        self.queue_log("Starting filter run...")
        self.queue_log(f"Mods folder: {mods_folder}")
        self.queue_log(f"Output folder: {output_folder}")

        def worker():
            try:
                filter_runner = ModrinthServerFilter(self.queue_log)
                checked, included, excluded, audit_csv, report_txt = filter_runner.run(mods_folder, output_folder)
                self.queue_log("Done.")
                self.queue_log(f"Checked: {checked}")
                self.queue_log(f"Included: {included}")
                self.queue_log(f"Excluded: {excluded}")
                self.queue_log(f"Audit CSV: {audit_csv}")
                self.queue_log(f"Report TXT: {report_txt}")
                self.status_var.set(f"Done: {included}/{checked} included")
                messagebox.showinfo(
                    "Finished",
                    f"Filtering completed.\n\nChecked: {checked}\nIncluded: {included}\nExcluded: {excluded}",
                )
            except Exception as error:
                self.queue_log(f"Failed: {error}")
                self.status_var.set("Failed")
                messagebox.showerror("Failed", f"Filtering failed:\n{error}")
            finally:
                self.start_button.configure(state="normal")

        self._worker = threading.Thread(target=worker, daemon=True)
        self._worker.start()


def main():
    root = Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
