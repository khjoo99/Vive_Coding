import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

try:
    from PIL import ImageGrab
except ImportError:
    ImageGrab = None


APP_TITLE = "Work Scene Loader"
DATA_FILE = "scenes.json"
SCREENSHOT_DIR = Path.home() / "Pictures" / "WorkSceneLoaderShots"


def safe_startfile(path: str) -> None:
    """Windows에서 파일/폴더/바로가기를 연다."""
    os.startfile(path)


class SceneManager:
    def __init__(self, data_file: str):
        self.data_file = data_file
        self.data = {
            "last_scene": None,
            "settings": {
                "auto_open_screenshot_folder": False
            },
            "scenes": []
        }
        self.load()

    def load(self):
        if not os.path.exists(self.data_file):
            self.save()
            return

        try:
            with open(self.data_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)

            if "last_scene" not in loaded:
                loaded["last_scene"] = None
            if "settings" not in loaded:
                loaded["settings"] = {"auto_open_screenshot_folder": False}
            if "auto_open_screenshot_folder" not in loaded["settings"]:
                loaded["settings"]["auto_open_screenshot_folder"] = False
            if "scenes" not in loaded:
                loaded["scenes"] = []

            for scene in loaded["scenes"]:
                scene.setdefault("memo", "")
                scene.setdefault("apps", [])
                scene.setdefault("folders", [])
                scene.setdefault("recent_files", [])

            self.data = loaded

        except Exception:
            messagebox.showwarning(
                "경고",
                "scenes.json을 읽는 중 문제가 발생했습니다.\n새 파일로 초기화합니다."
            )
            self.data = {
                "last_scene": None,
                "settings": {"auto_open_screenshot_folder": False},
                "scenes": []
            }
            self.save()

    def save(self):
        with open(self.data_file, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def get_scenes(self):
        return self.data.get("scenes", [])

    def get_scene_by_name(self, name: str):
        for scene in self.get_scenes():
            if scene["name"] == name:
                return scene
        return None

    def add_scene(self, scene: dict):
        if self.get_scene_by_name(scene["name"]):
            raise ValueError("같은 이름의 Scene가 이미 존재합니다.")
        self.data["scenes"].append(scene)
        self.save()

    def update_scene(self, original_name: str, new_scene: dict):
        scenes = self.get_scenes()
        for i, scene in enumerate(scenes):
            if scene["name"] == original_name:
                if original_name != new_scene["name"] and self.get_scene_by_name(new_scene["name"]):
                    raise ValueError("같은 이름의 Scene가 이미 존재합니다.")
                scenes[i] = new_scene
                if self.data.get("last_scene") == original_name:
                    self.data["last_scene"] = new_scene["name"]
                self.save()
                return
        raise ValueError("수정할 Scene를 찾지 못했습니다.")

    def delete_scene(self, name: str):
        before = len(self.data["scenes"])
        self.data["scenes"] = [s for s in self.data["scenes"] if s["name"] != name]
        after = len(self.data["scenes"])

        if before == after:
            raise ValueError("삭제할 Scene를 찾지 못했습니다.")

        if self.data.get("last_scene") == name:
            self.data["last_scene"] = None
        self.save()

    def set_last_scene(self, name: str):
        self.data["last_scene"] = name
        self.save()

    def get_last_scene(self):
        return self.data.get("last_scene")

    def get_auto_open_screenshot_folder(self) -> bool:
        return self.data.get("settings", {}).get("auto_open_screenshot_folder", False)

    def set_auto_open_screenshot_folder(self, value: bool):
        self.data.setdefault("settings", {})
        self.data["settings"]["auto_open_screenshot_folder"] = bool(value)
        self.save()


class SceneDialog(tk.Toplevel):
    def __init__(self, parent, scene=None):
        super().__init__(parent)
        self.title("Scene 추가" if scene is None else "Scene 수정")
        self.geometry("980x640")
        self.resizable(False, False)
        self.result = None

        self.transient(parent)
        self.grab_set()

        self.name_var = tk.StringVar(value="" if scene is None else scene.get("name", ""))
        self.memo_var = tk.StringVar(value="" if scene is None else scene.get("memo", ""))

        self.apps = [] if scene is None else list(scene.get("apps", []))
        self.folders = [] if scene is None else list(scene.get("folders", []))
        self.recent_files = [] if scene is None else list(scene.get("recent_files", []))

        self._build_ui()
        self._refresh_lists()

    def _build_ui(self):
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)

        top_form = ttk.Frame(root)
        top_form.pack(fill="x", pady=(0, 10))

        ttk.Label(top_form, text="Scene 이름").grid(row=0, column=0, sticky="w")
        ttk.Entry(top_form, textvariable=self.name_var, width=50).grid(row=1, column=0, sticky="ew", padx=(0, 10))

        ttk.Label(top_form, text="메모").grid(row=0, column=1, sticky="w")
        ttk.Entry(top_form, textvariable=self.memo_var, width=50).grid(row=1, column=1, sticky="ew")

        top_form.columnconfigure(0, weight=1)
        top_form.columnconfigure(1, weight=1)

        content = ttk.Frame(root)
        content.pack(fill="both", expand=True)

        left = ttk.LabelFrame(content, text="앱 경로 (.exe, .lnk 등)", padding=8)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        btn_row1 = ttk.Frame(left)
        btn_row1.pack(fill="x", pady=(0, 8))
        ttk.Button(btn_row1, text="앱 추가", command=self.add_app).pack(side="left")
        ttk.Button(btn_row1, text="선택 삭제", command=self.remove_selected_app).pack(side="left", padx=6)

        self.app_list = tk.Listbox(left, height=18)
        self.app_list.pack(fill="both", expand=True)

        middle = ttk.LabelFrame(content, text="폴더 경로", padding=8)
        middle.grid(row=0, column=1, sticky="nsew", padx=(0, 8))

        btn_row2 = ttk.Frame(middle)
        btn_row2.pack(fill="x", pady=(0, 8))
        ttk.Button(btn_row2, text="폴더 추가", command=self.add_folder).pack(side="left")
        ttk.Button(btn_row2, text="선택 삭제", command=self.remove_selected_folder).pack(side="left", padx=6)

        self.folder_list = tk.Listbox(middle, height=18)
        self.folder_list.pack(fill="both", expand=True)

        right = ttk.LabelFrame(content, text="최근 파일 바로가기", padding=8)
        right.grid(row=0, column=2, sticky="nsew")

        btn_row3 = ttk.Frame(right)
        btn_row3.pack(fill="x", pady=(0, 8))
        ttk.Button(btn_row3, text="파일 추가", command=self.add_recent_file).pack(side="left")
        ttk.Button(btn_row3, text="선택 삭제", command=self.remove_selected_recent_file).pack(side="left", padx=6)

        self.recent_file_list = tk.Listbox(right, height=18)
        self.recent_file_list.pack(fill="both", expand=True)

        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)
        content.columnconfigure(1, weight=1)
        content.columnconfigure(2, weight=1)

        bottom = ttk.Frame(root)
        bottom.pack(fill="x", pady=(12, 0))
        ttk.Button(bottom, text="저장", command=self.on_save).pack(side="right")
        ttk.Button(bottom, text="취소", command=self.destroy).pack(side="right", padx=6)

    def add_app(self):
        path = filedialog.askopenfilename(
            title="앱 파일 선택",
            filetypes=[("실행 파일/바로가기", "*.exe *.lnk"), ("모든 파일", "*.*")]
        )
        if path:
            self.apps.append(path)
            self._refresh_lists()

    def add_folder(self):
        path = filedialog.askdirectory(title="폴더 선택")
        if path:
            self.folders.append(path)
            self._refresh_lists()

    def add_recent_file(self):
        path = filedialog.askopenfilename(
            title="최근 파일로 등록할 파일 선택",
            filetypes=[("모든 파일", "*.*")]
        )
        if path:
            self.recent_files.append(path)
            self._refresh_lists()

    def remove_selected_app(self):
        selection = self.app_list.curselection()
        if selection:
            del self.apps[selection[0]]
            self._refresh_lists()

    def remove_selected_folder(self):
        selection = self.folder_list.curselection()
        if selection:
            del self.folders[selection[0]]
            self._refresh_lists()

    def remove_selected_recent_file(self):
        selection = self.recent_file_list.curselection()
        if selection:
            del self.recent_files[selection[0]]
            self._refresh_lists()

    def _refresh_lists(self):
        self.app_list.delete(0, tk.END)
        for item in self.apps:
            self.app_list.insert(tk.END, item)

        self.folder_list.delete(0, tk.END)
        for item in self.folders:
            self.folder_list.insert(tk.END, item)

        self.recent_file_list.delete(0, tk.END)
        for item in self.recent_files:
            self.recent_file_list.insert(tk.END, item)

    def on_save(self):
        name = self.name_var.get().strip()
        memo = self.memo_var.get().strip()

        if not name:
            messagebox.showerror("오류", "Scene 이름을 입력하세요.")
            return

        self.result = {
            "name": name,
            "memo": memo,
            "apps": self.apps,
            "folders": self.folders,
            "recent_files": self.recent_files
        }
        self.destroy()


class TemplateDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Scene 템플릿 추가")
        self.geometry("420x320")
        self.resizable(False, False)
        self.result = None

        self.transient(parent)
        self.grab_set()

        root = ttk.Frame(self, padding=16)
        root.pack(fill="both", expand=True)

        ttk.Label(
            root,
            text="추가할 템플릿을 선택하세요",
            font=("맑은 고딕", 12, "bold")
        ).pack(anchor="w", pady=(0, 12))

        ttk.Button(root, text="🎤 발표 모드", command=lambda: self.select_template("presentation")).pack(fill="x", pady=6)
        ttk.Button(root, text="📚 공부 모드", command=lambda: self.select_template("study")).pack(fill="x", pady=6)
        ttk.Button(root, text="💻 개발 모드", command=lambda: self.select_template("dev")).pack(fill="x", pady=6)
        ttk.Button(root, text="✨ 사용자 지정 템플릿", command=lambda: self.select_template("custom")).pack(fill="x", pady=6)
        ttk.Button(root, text="취소", command=self.destroy).pack(fill="x", pady=(18, 0))

    def select_template(self, template_type: str):
        self.result = template_type
        self.destroy()


class CustomTemplateDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("사용자 지정 템플릿")
        self.geometry("500x220")
        self.resizable(False, False)
        self.result = None

        self.transient(parent)
        self.grab_set()

        self.name_var = tk.StringVar()
        self.memo_var = tk.StringVar()

        root = ttk.Frame(self, padding=16)
        root.pack(fill="both", expand=True)

        ttk.Label(root, text="템플릿 이름", font=("맑은 고딕", 10, "bold")).pack(anchor="w")
        ttk.Entry(root, textvariable=self.name_var).pack(fill="x", pady=(4, 12))

        ttk.Label(root, text="메모", font=("맑은 고딕", 10, "bold")).pack(anchor="w")
        ttk.Entry(root, textvariable=self.memo_var).pack(fill="x", pady=(4, 12))

        btn_row = ttk.Frame(root)
        btn_row.pack(fill="x", pady=(8, 0))

        ttk.Button(btn_row, text="생성", command=self.on_create).pack(side="right")
        ttk.Button(btn_row, text="취소", command=self.destroy).pack(side="right", padx=6)

    def on_create(self):
        name = self.name_var.get().strip()
        memo = self.memo_var.get().strip()

        if not name:
            messagebox.showerror("오류", "템플릿 이름을 입력하세요.")
            return

        self.result = {
            "name": name,
            "memo": memo
        }
        self.destroy()


class WorkSceneLoaderApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1220x720")
        self.minsize(1080, 620)

        self.manager = SceneManager(DATA_FILE)
        self.selected_scene_name = None
        self.quick_panel_visible = True

        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

        self.auto_open_shot_var = tk.BooleanVar(value=self.manager.get_auto_open_screenshot_folder())

        self._build_ui()
        self._refresh_scene_list()
        self._load_last_scene()

    def _build_ui(self):
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(0, weight=1)

        left = ttk.Frame(self, padding=12)
        left.grid(row=0, column=0, sticky="nsew")

        header = ttk.Frame(left)
        header.pack(fill="x")

        ttk.Label(
            header,
            text="Work Scene Loader",
            font=("맑은 고딕", 20, "bold")
        ).pack(side="left")

        ttk.Button(
            header,
            text="퀵패널 숨김/보이기",
            command=self.toggle_quick_panel
        ).pack(side="right")

        desc = ttk.Label(
            left,
            text="작업 Scene를 저장하고, 큰 버튼으로 한 번에 실행하고, 옆 퀵패널에서 스크린샷/메모/폴더 열기 등을 바로 사용할 수 있습니다.",
            wraplength=700,
            foreground="#444"
        )
        desc.pack(fill="x", pady=(8, 10))

        action_bar = ttk.Frame(left)
        action_bar.pack(fill="x", pady=(0, 10))

        ttk.Button(action_bar, text="Scene 추가", command=self.add_scene).pack(side="left")
        ttk.Button(action_bar, text="Scene 수정", command=self.edit_scene).pack(side="left", padx=6)
        ttk.Button(action_bar, text="Scene 삭제", command=self.delete_scene).pack(side="left")
        ttk.Button(action_bar, text="템플릿 추가", command=self.add_template_scene).pack(side="left", padx=6)

        big_run_frame = ttk.Frame(left)
        big_run_frame.pack(fill="x", pady=(0, 12))

        self.big_run_button = tk.Button(
            big_run_frame,
            text="▶ 선택한 Scene 실행",
            font=("맑은 고딕", 18, "bold"),
            height=2,
            command=self.run_selected_scene,
            bg="#1f6feb",
            fg="white",
            activebackground="#1558b0",
            activeforeground="white",
            relief="flat",
            cursor="hand2"
        )
        self.big_run_button.pack(fill="x")

        main_split = ttk.Frame(left)
        main_split.pack(fill="both", expand=True)

        list_frame = ttk.LabelFrame(main_split, text="Scene 목록", padding=8)
        list_frame.pack(side="left", fill="both", expand=True, padx=(0, 8))

        self.scene_listbox = tk.Listbox(list_frame, font=("맑은 고딕", 11))
        self.scene_listbox.pack(side="left", fill="both", expand=True)
        self.scene_listbox.bind("<<ListboxSelect>>", self.on_scene_select)
        self.scene_listbox.bind("<Double-Button-1>", lambda e: self.run_selected_scene())

        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.scene_listbox.yview)
        scrollbar.pack(side="right", fill="y")
        self.scene_listbox.config(yscrollcommand=scrollbar.set)

        right_info = ttk.Frame(main_split)
        right_info.pack(side="left", fill="both", expand=True)

        detail_frame = ttk.LabelFrame(right_info, text="Scene 상세", padding=10)
        detail_frame.pack(fill="both", expand=True)

        self.detail_text = tk.Text(detail_frame, height=14, wrap="word", state="disabled")
        self.detail_text.pack(fill="both", expand=True)

        recent_scene_frame = ttk.LabelFrame(right_info, text="이 Scene의 최근 파일 바로가기", padding=8)
        recent_scene_frame.pack(fill="both", expand=True, pady=(10, 0))

        self.scene_recent_file_listbox = tk.Listbox(recent_scene_frame, height=8)
        self.scene_recent_file_listbox.pack(side="left", fill="both", expand=True)
        self.scene_recent_file_listbox.bind("<Double-Button-1>", lambda e: self.open_selected_scene_recent_file())

        recent_scroll = ttk.Scrollbar(recent_scene_frame, orient="vertical", command=self.scene_recent_file_listbox.yview)
        recent_scroll.pack(side="right", fill="y")
        self.scene_recent_file_listbox.config(yscrollcommand=recent_scroll.set)

        recent_scene_btn_row = ttk.Frame(right_info)
        recent_scene_btn_row.pack(fill="x", pady=(8, 0))
        ttk.Button(recent_scene_btn_row, text="선택 파일 열기", command=self.open_selected_scene_recent_file).pack(side="left")

        self.quick_panel = ttk.Frame(self, padding=12)
        self.quick_panel.grid(row=0, column=1, sticky="nsew")
        self.quick_panel.columnconfigure(0, weight=1)

        qp_title = ttk.Label(
            self.quick_panel,
            text="퀵 툴 패널",
            font=("맑은 고딕", 16, "bold")
        )
        qp_title.grid(row=0, column=0, sticky="w", pady=(0, 8))

        qp_desc = ttk.Label(
            self.quick_panel,
            text="Scene 실행 후 자주 쓰는 기능을 여기서 바로 실행할 수 있습니다.",
            wraplength=360
        )
        qp_desc.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        tools = ttk.LabelFrame(self.quick_panel, text="빠른 실행", padding=10)
        tools.grid(row=2, column=0, sticky="nsew")
        tools.columnconfigure(0, weight=1)

        ttk.Button(tools, text="📸 전체 화면 스크린샷", command=self.take_screenshot).grid(row=0, column=0, sticky="ew", pady=4)
        ttk.Button(tools, text="🖼 스크린샷 폴더 열기", command=self.open_screenshot_folder).grid(row=1, column=0, sticky="ew", pady=4)
        ttk.Button(tools, text="📝 메모장 열기", command=self.open_notepad).grid(row=2, column=0, sticky="ew", pady=4)
        ttk.Button(tools, text="📂 다운로드 폴더 열기", command=self.open_downloads).grid(row=3, column=0, sticky="ew", pady=4)
        ttk.Button(tools, text="🔁 최근 Scene 다시 실행", command=self.run_last_scene).grid(row=4, column=0, sticky="ew", pady=4)

        option_box = ttk.LabelFrame(self.quick_panel, text="옵션", padding=10)
        option_box.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        ttk.Checkbutton(
            option_box,
            text="스크린샷 후 자동으로 폴더 열기",
            variable=self.auto_open_shot_var,
            command=self.on_toggle_auto_open_screenshot_folder
        ).pack(anchor="w")

        status_box = ttk.LabelFrame(self.quick_panel, text="상태", padding=10)
        status_box.grid(row=4, column=0, sticky="ew", pady=(12, 0))

        self.status_var = tk.StringVar(value="준비됨")
        ttk.Label(status_box, textvariable=self.status_var, wraplength=360).pack(anchor="w")

    def on_toggle_auto_open_screenshot_folder(self):
        self.manager.set_auto_open_screenshot_folder(self.auto_open_shot_var.get())
        if self.auto_open_shot_var.get():
            self.status_var.set("옵션 저장: 스크린샷 후 폴더 자동 열기 ON")
        else:
            self.status_var.set("옵션 저장: 스크린샷 후 폴더 자동 열기 OFF")

    def toggle_quick_panel(self):
        self.quick_panel_visible = not self.quick_panel_visible
        if self.quick_panel_visible:
            self.quick_panel.grid()
        else:
            self.quick_panel.grid_remove()

    def _refresh_scene_list(self):
        current = self.selected_scene_name
        self.scene_listbox.delete(0, tk.END)

        scenes = self.manager.get_scenes()
        for scene in scenes:
            self.scene_listbox.insert(tk.END, scene["name"])

        if current:
            names = [s["name"] for s in scenes]
            if current in names:
                idx = names.index(current)
                self.scene_listbox.selection_set(idx)
                self.scene_listbox.see(idx)

    def _load_last_scene(self):
        last_scene = self.manager.get_last_scene()
        if not last_scene:
            return

        names = [s["name"] for s in self.manager.get_scenes()]
        if last_scene in names:
            idx = names.index(last_scene)
            self.scene_listbox.selection_clear(0, tk.END)
            self.scene_listbox.selection_set(idx)
            self.scene_listbox.see(idx)
            self.selected_scene_name = last_scene
            self.show_scene_detail(last_scene)

    def on_scene_select(self, event=None):
        selection = self.scene_listbox.curselection()
        if not selection:
            return
        idx = selection[0]
        name = self.scene_listbox.get(idx)
        self.selected_scene_name = name
        self.show_scene_detail(name)

    def show_scene_detail(self, scene_name: str):
        scene = self.manager.get_scene_by_name(scene_name)
        if not scene:
            return

        lines = [
            f"이름: {scene['name']}",
            f"메모: {scene.get('memo', '') or '-'}",
            "",
            "[앱 목록]"
        ]

        apps = scene.get("apps", [])
        lines.extend([f"- {a}" for a in apps] if apps else ["- 없음"])

        lines.append("")
        lines.append("[폴더 목록]")
        folders = scene.get("folders", [])
        lines.extend([f"- {f}" for f in folders] if folders else ["- 없음"])

        lines.append("")
        lines.append("[최근 파일]")
        recent_files = scene.get("recent_files", [])
        lines.extend([f"- {rf}" for rf in recent_files] if recent_files else ["- 없음"])

        self.detail_text.config(state="normal")
        self.detail_text.delete("1.0", tk.END)
        self.detail_text.insert("1.0", "\n".join(lines))
        self.detail_text.config(state="disabled")

        self.scene_recent_file_listbox.delete(0, tk.END)
        for rf in recent_files:
            self.scene_recent_file_listbox.insert(tk.END, rf)

    def clear_detail(self):
        self.detail_text.config(state="normal")
        self.detail_text.delete("1.0", tk.END)
        self.detail_text.config(state="disabled")
        self.scene_recent_file_listbox.delete(0, tk.END)

    def get_selected_scene(self):
        if not self.selected_scene_name:
            selection = self.scene_listbox.curselection()
            if not selection:
                return None
            self.selected_scene_name = self.scene_listbox.get(selection[0])

        return self.manager.get_scene_by_name(self.selected_scene_name)

    def add_scene(self):
        dialog = SceneDialog(self)
        self.wait_window(dialog)

        if dialog.result:
            try:
                self.manager.add_scene(dialog.result)
                self.selected_scene_name = dialog.result["name"]
                self._refresh_scene_list()
                self.show_scene_detail(dialog.result["name"])
                self.status_var.set(f"Scene 추가 완료: {dialog.result['name']}")
            except Exception as e:
                messagebox.showerror("오류", str(e))

    def edit_scene(self):
        scene = self.get_selected_scene()
        if not scene:
            messagebox.showinfo("안내", "수정할 Scene를 먼저 선택하세요.")
            return

        dialog = SceneDialog(self, scene=scene)
        self.wait_window(dialog)

        if dialog.result:
            try:
                self.manager.update_scene(scene["name"], dialog.result)
                self.selected_scene_name = dialog.result["name"]
                self._refresh_scene_list()
                self.show_scene_detail(dialog.result["name"])
                self.status_var.set(f"Scene 수정 완료: {dialog.result['name']}")
            except Exception as e:
                messagebox.showerror("오류", str(e))

    def delete_scene(self):
        scene = self.get_selected_scene()
        if not scene:
            messagebox.showinfo("안내", "삭제할 Scene를 먼저 선택하세요.")
            return

        ok = messagebox.askyesno("확인", f"'{scene['name']}' Scene를 삭제할까요?")
        if not ok:
            return

        try:
            self.manager.delete_scene(scene["name"])
            self.selected_scene_name = None
            self._refresh_scene_list()
            self.clear_detail()
            self.status_var.set(f"Scene 삭제 완료: {scene['name']}")
        except Exception as e:
            messagebox.showerror("오류", str(e))

    def add_template_scene(self):
        dialog = TemplateDialog(self)
        self.wait_window(dialog)

        if not dialog.result:
            return

        existing_names = {scene["name"] for scene in self.manager.get_scenes()}

        if dialog.result == "custom":
            custom_dialog = CustomTemplateDialog(self)
            self.wait_window(custom_dialog)

            if not custom_dialog.result:
                return

            base_name = custom_dialog.result["name"]
            memo = custom_dialog.result["memo"]
            final_name = self.make_unique_name(base_name, existing_names)

            template_scene = {
                "name": final_name,
                "memo": memo if memo else "사용자 지정 템플릿으로 만든 Scene",
                "apps": [],
                "folders": [],
                "recent_files": []
            }

            try:
                self.manager.add_scene(template_scene)
                self.selected_scene_name = template_scene["name"]
                self._refresh_scene_list()
                self.show_scene_detail(template_scene["name"])
                self.status_var.set(f"사용자 지정 템플릿 추가 완료: {template_scene['name']}")

                edit_dialog = SceneDialog(self, scene=template_scene)
                self.wait_window(edit_dialog)

                if edit_dialog.result:
                    self.manager.update_scene(template_scene["name"], edit_dialog.result)
                    self.selected_scene_name = edit_dialog.result["name"]
                    self._refresh_scene_list()
                    self.show_scene_detail(edit_dialog.result["name"])
                    self.status_var.set(f"사용자 지정 템플릿 설정 완료: {edit_dialog.result['name']}")

            except Exception as e:
                messagebox.showerror("오류", str(e))

            return

        template_scene = self.build_template_scene(dialog.result, existing_names)

        try:
            self.manager.add_scene(template_scene)
            self.selected_scene_name = template_scene["name"]
            self._refresh_scene_list()
            self.show_scene_detail(template_scene["name"])
            self.status_var.set(f"템플릿 Scene 추가 완료: {template_scene['name']}")
        except Exception as e:
            messagebox.showerror("오류", str(e))

    def build_template_scene(self, template_type: str, existing_names) -> dict:
        downloads = str(Path.home() / "Downloads")
        documents = str(Path.home() / "Documents")
        desktop = str(Path.home() / "Desktop")

        notepad_path = r"C:\Windows\System32\notepad.exe"

        if template_type == "presentation":
            base_name = "발표 모드"
            memo = "발표 준비용 Scene. 메모장과 자료 폴더를 빠르게 엽니다."
            apps = [notepad_path]
            folders = [downloads, desktop]
            recent_files = []

        elif template_type == "study":
            base_name = "공부 모드"
            memo = "공부용 Scene. 문서 폴더와 다운로드 폴더를 중심으로 엽니다."
            apps = [notepad_path]
            folders = [documents, downloads]
            recent_files = []

        elif template_type == "dev":
            base_name = "개발 모드"
            memo = "개발용 Scene. 메모장과 작업 폴더를 빠르게 엽니다. VSCode 경로는 직접 추가하세요."
            apps = [notepad_path]
            folders = [desktop, documents]
            recent_files = []

        else:
            raise ValueError("알 수 없는 템플릿입니다.")

        final_name = self.make_unique_name(base_name, existing_names)
        return {
            "name": final_name,
            "memo": memo,
            "apps": [p for p in apps if os.path.exists(p)],
            "folders": [p for p in folders if os.path.exists(p)],
            "recent_files": [p for p in recent_files if os.path.exists(p)]
        }

    def make_unique_name(self, base_name: str, existing_names) -> str:
        if base_name not in existing_names:
            return base_name

        idx = 2
        while f"{base_name} {idx}" in existing_names:
            idx += 1
        return f"{base_name} {idx}"

    def run_selected_scene(self):
        scene = self.get_selected_scene()
        if not scene:
            messagebox.showinfo("안내", "실행할 Scene를 먼저 선택하세요.")
            return
        self.run_scene(scene)

    def run_last_scene(self):
        last_scene_name = self.manager.get_last_scene()
        if not last_scene_name:
            messagebox.showinfo("안내", "최근 실행한 Scene가 없습니다.")
            return

        scene = self.manager.get_scene_by_name(last_scene_name)
        if not scene:
            messagebox.showwarning("경고", "최근 Scene 정보를 찾지 못했습니다.")
            return

        self.run_scene(scene)

    def run_scene(self, scene: dict):
        launched = 0
        failed = []

        for app in scene.get("apps", []):
            if not os.path.exists(app):
                failed.append(f"[앱 없음] {app}")
                continue
            try:
                safe_startfile(app)
                launched += 1
            except Exception as e:
                failed.append(f"[앱 실패] {app} ({e})")

        for folder in scene.get("folders", []):
            if not os.path.exists(folder):
                failed.append(f"[폴더 없음] {folder}")
                continue
            try:
                safe_startfile(folder)
                launched += 1
            except Exception as e:
                failed.append(f"[폴더 실패] {folder} ({e})")

        self.manager.set_last_scene(scene["name"])
        self.status_var.set(f"Scene 실행 완료: {scene['name']} / 실행 수: {launched}")

        if failed:
            messagebox.showwarning(
                "일부 실행 실패",
                "아래 항목에서 문제가 발생했습니다.\n\n" + "\n".join(failed[:10])
            )

    def open_selected_scene_recent_file(self):
        scene = self.get_selected_scene()
        if not scene:
            messagebox.showinfo("안내", "Scene를 먼저 선택하세요.")
            return

        selection = self.scene_recent_file_listbox.curselection()
        if not selection:
            messagebox.showinfo("안내", "열 파일을 선택하세요.")
            return

        file_path = self.scene_recent_file_listbox.get(selection[0])
        if not os.path.exists(file_path):
            messagebox.showwarning("경고", f"파일을 찾을 수 없습니다.\n{file_path}")
            return

        try:
            safe_startfile(file_path)
            self.status_var.set(f"최근 파일 열기: {Path(file_path).name}")
        except Exception as e:
            messagebox.showerror("오류", f"파일을 열 수 없습니다.\n{e}")

    def take_screenshot(self):
        if ImageGrab is None:
            messagebox.showerror(
                "오류",
                "Pillow가 설치되어 있지 않습니다.\n\npip install pillow"
            )
            return

        try:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            now = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = SCREENSHOT_DIR / f"screenshot_{now}.png"
            img = ImageGrab.grab()
            img.save(path)

            self.status_var.set(f"스크린샷 저장 완료: {path.name}")

            if self.auto_open_shot_var.get():
                safe_startfile(str(SCREENSHOT_DIR))

            messagebox.showinfo("완료", f"스크린샷 저장됨\n{path}")

        except Exception as e:
            messagebox.showerror("오류", f"스크린샷 저장 실패\n{e}")

    def open_screenshot_folder(self):
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        safe_startfile(str(SCREENSHOT_DIR))
        self.status_var.set("스크린샷 폴더 열기")

    def open_notepad(self):
        try:
            subprocess.Popen(["notepad.exe"])
            self.status_var.set("메모장 실행")
        except Exception as e:
            messagebox.showerror("오류", f"메모장을 열 수 없습니다.\n{e}")

    def open_downloads(self):
        downloads = Path.home() / "Downloads"
        if downloads.exists():
            safe_startfile(str(downloads))
            self.status_var.set("다운로드 폴더 열기")
        else:
            messagebox.showwarning("경고", "다운로드 폴더를 찾을 수 없습니다.")

    def run(self):
        self.mainloop()


if __name__ == "__main__":
    app = WorkSceneLoaderApp()
    app.run()