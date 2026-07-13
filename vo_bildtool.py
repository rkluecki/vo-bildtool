import os
import sys
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox
from tkinter import ttk
from PIL import Image, ImageTk
from pathlib import Path

APP_NAME = "Pagina"
APP_TITLE = "Pagina – Historisches Bildwerkzeug"
APP_VERSION = "1.0.0"
APP_SUITE = "Historische Software-Suite"
APP_AUTHOR = "Ronald Klückmann"
APP_COPYRIGHT = "© 2026 Ronald Klückmann. Alle Rechte vorbehalten."
APP_TITLE_WITH_VERSION = f"{APP_TITLE} · Version {APP_VERSION}"
APP_COPYRIGHT_SHORT = f"Version {APP_VERSION} · © 2026 Ronald Klückmann"

#
# erste Python Programm
#


def resource_path(relative_path):
    """Pfad funktioniert im normalen Python-Start und später auch in der EXE."""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)


def suite_resource_path(filename):
    """
    Liefert den Pfad zu den offiziellen Pagina-Suite-Ressourcen.

    Erwartete Struktur:
    Pagina
    ├── app
    │   └── Python
    └── resources
        ├── icon.png
        ├── icon.ico
        └── startbild.png
    """
    if getattr(sys, "frozen", False):
        current = Path(sys.executable).resolve().parent
    else:
        current = Path(__file__).resolve().parent

    while current is not None:
        candidate = current / "resources"

        if (
            candidate.exists()
            and (candidate / "icon.png").exists()
            and (candidate / "icon.ico").exists()
            and (candidate / "startbild.png").exists()
        ):
            return candidate / filename

        parent = current.parent

        if parent == current:
            break

        current = parent

    raise FileNotFoundError(
        "Der Suite-Ressourcenordner für Pagina wurde nicht gefunden. "
        "Erwartet wird ein Ordner 'resources' mit icon.png, icon.ico und startbild.png."
    )


def show_splash(root):
    splash = tk.Toplevel(root)
    splash.overrideredirect(True)
    splash.configure(bg="#3A4842")

    image_path = suite_resource_path("startbild.png")

    splash_width = 700
    splash_height = 700
    frame_padding = 10

    image = Image.open(image_path)
    image = image.resize(
        (splash_width - 2 * frame_padding, splash_height - 2 * frame_padding),
        Image.LANCZOS,
    )
    splash_image = ImageTk.PhotoImage(image)

    outer_frame = tk.Frame(
        splash,
        bg="#3A4842",
        padx=frame_padding,
        pady=frame_padding,
    )
    outer_frame.pack(fill="both", expand=True)

    inner_frame = tk.Frame(
        outer_frame,
        bg="#F8F5EF",
        highlightbackground="#8C9C94",
        highlightthickness=1,
        bd=0,
    )
    inner_frame.pack(fill="both", expand=True)

    lbl_image = tk.Label(
        inner_frame,
        image=splash_image,
        borderwidth=0,
        bg="#F8F5EF",
    )
    lbl_image.image = splash_image
    lbl_image.pack(fill="both", expand=True)

    screen_width = splash.winfo_screenwidth()
    screen_height = splash.winfo_screenheight()

    x = (screen_width - splash_width) // 2
    y = (screen_height - splash_height) // 2

    splash.geometry(f"{splash_width}x{splash_height}+{x}+{y}")

    return splash


def set_window_icon(window):
    """
    Setzt das Pagina-Fenstericon aus dem offiziellen Suite-resources-Ordner.
    Nutzt sowohl iconbitmap (.ico) als auch iconphoto (.png),
    weil Tkinter unter Windows je nach Startart unterschiedlich reagiert.
    """
    try:
        icon_ico_path = suite_resource_path("icon.ico")
        window.iconbitmap(str(icon_ico_path))
    except Exception as e:
        print(f"Fenstericon .ico konnte nicht geladen werden: {e}")

    try:
        icon_png_path = suite_resource_path("icon.png")
        icon_image = tk.PhotoImage(file=str(icon_png_path))

        # Referenz speichern, sonst kann Tkinter das Bild wieder verlieren
        window._pagina_icon_image = icon_image

        window.iconphoto(True, icon_image)
    except Exception as e:
        print(f"Fenstericon .png konnte nicht geladen werden: {e}")


class VOBildTool:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE_WITH_VERSION)
        self.root.geometry("1400x900")
        self.root.state("zoomed")

        self.image_files = []
        self.current_index = 0
        self.current_folder = None
        self.current_pil_image = None
        self.current_tk_image = None
        self.rotation_map = {}
        self.crop_map = {}

        self.crop_start_x = None
        self.crop_start_y = None
        self.crop_rect_id = None
        self.crop_end_x = None
        self.crop_end_y = None

        self.dragging_crop = False
        self.drag_offset_x = 0
        self.drag_offset_y = 0

        self.display_image_x = 0
        self.display_image_y = 0
        self.display_image_width = 0
        self.display_image_height = 0
        self.original_image_width = 0
        self.original_image_height = 0

        self.allowed_extensions = (
            ".gif",
            ".jpg",
            ".jpeg",
            ".png",
            ".tif",
            ".tiff",
            ".bmp",
        )

        self.build_ui()
        self.root.bind("<Right>", self.next_image)
        self.root.bind("<Left>", self.previous_image)
        self.root.bind("r", self.rotate_right)
        self.root.bind("l", self.rotate_left)
        self.root.bind("u", self.rotate_180)
        self.root.bind("0", self.reset_rotation)

    def build_ui(self):
        top_frame = tk.Frame(self.root)
        top_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=10)

        self.btn_open_folder = tk.Button(
            top_frame, text="Ordner öffnen", command=self.open_folder, width=20
        )
        self.btn_open_folder.pack(side=tk.LEFT)

        self.btn_next = tk.Button(
            top_frame, text="Nächstes →", command=self.next_image, width=15
        )
        self.btn_next.pack(side=tk.LEFT, padx=5)

        self.btn_jump_back = tk.Button(
            top_frame, text="<< 10", command=self.jump_back_10, width=8
        )
        self.btn_jump_back.pack(side=tk.LEFT, padx=5)

        self.btn_jump_forward = tk.Button(
            top_frame, text="10 >>", command=self.jump_forward_10, width=8
        )
        self.btn_jump_forward.pack(side=tk.LEFT, padx=5)

        self.btn_prev = tk.Button(
            top_frame, text="← Vorheriges", command=self.previous_image, width=15
        )
        self.btn_prev.pack(side=tk.LEFT, padx=5)

        self.btn_rotate_left = tk.Button(
            top_frame, text="Links ⟲", command=self.rotate_left, width=15
        )
        self.btn_rotate_left.pack(side=tk.LEFT, padx=5)

        self.btn_rotate_right = tk.Button(
            top_frame, text="Rechts ⟳", command=self.rotate_right, width=15
        )
        self.btn_rotate_right.pack(side=tk.LEFT, padx=5)

        self.btn_rotate_180 = tk.Button(
            top_frame, text="180°", command=self.rotate_180, width=10
        )
        self.btn_rotate_180.pack(side=tk.LEFT, padx=5)

        self.btn_reset = tk.Button(
            top_frame, text="Reset", command=self.reset_rotation, width=10
        )
        self.btn_reset.pack(side=tk.LEFT, padx=5)

        self.btn_save = tk.Button(
            top_frame, text="Speichern", command=self.save_images, width=12
        )
        self.btn_save.pack(side=tk.LEFT, padx=5)

        self.lbl_goto = tk.Label(top_frame, text="Gehe zu Bild:")
        self.lbl_goto.pack(side=tk.LEFT, padx=(15, 5))

        vcmd = (self.root.register(self.validate_number), "%P")

        self.entry_goto = tk.Entry(
            top_frame, width=8, validate="key", validatecommand=vcmd
        )
        self.entry_goto.pack(side=tk.LEFT, padx=5)

        self.btn_goto = tk.Button(
            top_frame, text="Gehe zu", command=self.go_to_image, width=10
        )
        self.btn_goto.pack(side=tk.LEFT, padx=5)

        self.entry_goto.bind("<Return>", self.go_to_image)

        self.lbl_folder = tk.Label(top_frame, text="Kein Ordner gewählt", anchor="w")
        self.lbl_folder.pack(side=tk.LEFT, padx=10)

        # Kleiner Branding-Bereich oben rechts
        self.logo_frame = tk.Frame(
            top_frame, bg="#F8F5EF", bd=1, relief=tk.SOLID, padx=8, pady=6
        )
        self.logo_frame.pack(side=tk.RIGHT, padx=(20, 10), pady=(0, 4), anchor="ne")

        try:
            logo_path = suite_resource_path("icon.png")

            logo_image = Image.open(logo_path)
            logo_image = logo_image.resize((70, 70), Image.LANCZOS)

            self.logo_tk_image = ImageTk.PhotoImage(logo_image)

            self.lbl_logo = tk.Label(
                self.logo_frame, image=self.logo_tk_image, borderwidth=0
            )
            self.lbl_logo.pack(anchor="e")

        except Exception as e:
            self.lbl_logo = tk.Label(
                self.logo_frame,
                text="Pagina",
                font=("Georgia", 16, "bold"),
                fg="#23424A",
            )
            self.lbl_logo.pack(anchor="e")

        self.lbl_logo_year = tk.Label(
            self.logo_frame,
            text=APP_COPYRIGHT_SHORT,
            font=("Segoe UI", 8),
            fg="#6B5A35",
        )
        self.lbl_logo_year.pack(anchor="e")

        self.btn_about = tk.Button(
            self.logo_frame, text="Über", command=self.show_about_dialog, width=8
        )
        self.btn_about.pack(anchor="e", pady=(4, 0))

        info_frame = tk.Frame(self.root)
        info_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=(0, 10))

        self.lbl_file = tk.Label(info_frame, text="Keine Datei geladen", anchor="w")
        self.lbl_file.pack(side=tk.TOP, fill=tk.X)

        self.lbl_count = tk.Label(info_frame, text="Bild 0 von 0", anchor="w")
        self.lbl_count.pack(side=tk.TOP, fill=tk.X)

        self.image_frame = tk.Frame(self.root, bd=2, relief=tk.SUNKEN)
        self.image_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=10)

        #  self.canvas = tk.Canvas(self.image_frame, bg="black")
        self.canvas = tk.Canvas(self.image_frame, bg="#777777")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.root.bind("<Configure>", self.on_window_resize)
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

        self.progress = ttk.Progressbar(
            self.root, orient="horizontal", length=300, mode="determinate"
        )
        self.progress.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=5)

        self.lbl_progress = tk.Label(self.root, text="", anchor="w")
        self.lbl_progress.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(0, 5))

    def show_about_dialog(self):
        messagebox.showinfo(
            f"Über {APP_NAME}",
            f"{APP_TITLE}\n"
            f"Version {APP_VERSION}\n\n"
            f"{APP_SUITE}\n\n"
            f"{APP_COPYRIGHT}\n\n"
            "Private Forschungs- und Sammlungssoftware.",
        )

    def open_folder(self):
        folder = filedialog.askdirectory(title="Bildordner auswählen")

        if not folder:
            return

        self.current_folder = folder
        self.lbl_folder.config(text=folder)

        self.load_images_from_folder(folder)

    def load_images_from_folder(self, folder):
        files = []

        try:
            for file_name in os.listdir(folder):
                full_path = os.path.join(folder, file_name)

                if os.path.isfile(full_path) and file_name.lower().endswith(
                    self.allowed_extensions
                ):
                    files.append(full_path)

            files.sort()

            self.image_files = files
            self.current_index = 0

            if not self.image_files:
                self.current_pil_image = None
                self.current_tk_image = None
                self.image_label.config(
                    image="", text="Keine Bilddateien im Ordner gefunden"
                )
                self.lbl_file.config(text="Keine Datei geladen")
                self.lbl_count.config(text="Bild 0 von 0")
                messagebox.showinfo(
                    "Hinweis",
                    "Im gewählten Ordner wurden keine unterstützten Bilddateien gefunden.",
                )
                return

            self.show_current_image()

        except Exception as e:
            messagebox.showerror("Fehler", f"Ordner konnte nicht geladen werden:\n{e}")

    def show_current_image(self):
        if not self.image_files:
            return

        image_path = self.image_files[self.current_index]

        try:
            image = Image.open(image_path)
            self.current_pil_image = image

            self.update_image_preview()

            file_name = os.path.basename(image_path)
            self.lbl_file.config(text=f"Datei: {file_name}")
            path = self.image_files[self.current_index]
            rotation = self.rotation_map.get(path, 0)

            self.lbl_count.config(
                text=f"Bild {self.current_index + 1} von {len(self.image_files)}   |   Drehung: {rotation}°"
            )

        except Exception as e:
            messagebox.showerror("Fehler", f"Bild konnte nicht geöffnet werden:\n{e}")

    def update_image_preview(self):
        if self.current_pil_image is None:
            return

        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        if canvas_width < 50 or canvas_height < 50:
            self.root.after(100, self.update_image_preview)
            return

        path = self.image_files[self.current_index]
        rotation = self.rotation_map.get(path, 0)

        image_copy = self.current_pil_image.copy().rotate(rotation, expand=True)

        self.original_image_width = image_copy.width
        self.original_image_height = image_copy.height

        image_copy.thumbnail((canvas_width - 20, canvas_height - 20))

        self.display_image_width = image_copy.width
        self.display_image_height = image_copy.height

        self.current_tk_image = ImageTk.PhotoImage(image_copy)

        self.canvas.delete("all")

        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        image_x = (canvas_width - self.display_image_width) // 2
        image_y = (canvas_height - self.display_image_height) // 2

        self.display_image_x = image_x
        self.display_image_y = image_y

        self.canvas.create_image(
            image_x, image_y, image=self.current_tk_image, anchor="nw"
        )

        path = self.image_files[self.current_index]
        saved_crop = self.crop_map.get(path)

        if saved_crop:
            img_x1, img_y1, img_x2, img_y2 = saved_crop

            scale_x = self.display_image_width / self.original_image_width
            scale_y = self.display_image_height / self.original_image_height

            x1 = self.display_image_x + int(img_x1 * scale_x)
            y1 = self.display_image_y + int(img_y1 * scale_y)
            x2 = self.display_image_x + int(img_x2 * scale_x)
            y2 = self.display_image_y + int(img_y2 * scale_y)

            self.crop_rect_id = self.canvas.create_rectangle(
                x1, y1, x2, y2, outline="red", width=2
            )
        else:
            self.crop_rect_id = None

        path = self.image_files[self.current_index]
        rotation = self.rotation_map.get(path, 0)
        self.lbl_count.config(
            text=f"Bild {self.current_index + 1} von {len(self.image_files)}   |   Drehung: {rotation}°"
        )

    def get_crop_box_for_current_image(self):
        path = self.image_files[self.current_index]
        saved_crop = self.crop_map.get(path)

        if not saved_crop:
            return None

        x1, y1, x2, y2 = saved_crop

        x_left = min(x1, x2)
        y_top = min(y1, y2)
        x_right = max(x1, x2)
        y_bottom = max(y1, y2)

        image_left = self.display_image_x
        image_top = self.display_image_y
        image_right = self.display_image_x + self.display_image_width
        image_bottom = self.display_image_y + self.display_image_height

        x_left = max(x_left, image_left)
        y_top = max(y_top, image_top)
        x_right = min(x_right, image_right)
        y_bottom = min(y_bottom, image_bottom)

        if x_right <= x_left or y_bottom <= y_top:
            return None

        rel_x1 = x_left - self.display_image_x
        rel_y1 = y_top - self.display_image_y
        rel_x2 = x_right - self.display_image_x
        rel_y2 = y_bottom - self.display_image_y

        scale_x = self.original_image_width / self.display_image_width
        scale_y = self.original_image_height / self.display_image_height

        img_x1 = int(rel_x1 * scale_x)
        img_y1 = int(rel_y1 * scale_y)
        img_x2 = int(rel_x2 * scale_x)
        img_y2 = int(rel_y2 * scale_y)

        img_x1 = max(0, min(img_x1, self.original_image_width))
        img_y1 = max(0, min(img_y1, self.original_image_height))
        img_x2 = max(0, min(img_x2, self.original_image_width))
        img_y2 = max(0, min(img_y2, self.original_image_height))

        if img_x2 <= img_x1 or img_y2 <= img_y1:
            return None

        return (img_x1, img_y1, img_x2, img_y2)

    def on_window_resize(self, event):
        if self.current_pil_image is not None:
            self.update_image_preview()

    def next_image(self, event=None):

        if not self.image_files:
            return

        if self.current_index < len(self.image_files) - 1:
            self.current_index += 1
            self.show_current_image()

    def previous_image(self, event=None):

        if not self.image_files:
            return

        if self.current_index > 0:
            self.current_index -= 1
            self.show_current_image()

    def jump_forward_10(self):
        if not self.image_files:
            return

        self.current_index = min(self.current_index + 10, len(self.image_files) - 1)
        self.show_current_image()

    def jump_back_10(self):
        if not self.image_files:
            return

        self.current_index = max(self.current_index - 10, 0)
        self.show_current_image()

    def go_to_image(self, event=None):
        if not self.image_files:
            return

        value = self.entry_goto.get().strip()

        if not value.isdigit():
            messagebox.showwarning(
                "Ungültige Eingabe", "Bitte eine Bildnummer eingeben."
            )
            return

        image_number = int(value)

        if image_number < 1 or image_number > len(self.image_files):
            messagebox.showwarning(
                "Ungültige Bildnummer",
                f"Bitte eine Zahl zwischen 1 und {len(self.image_files)} eingeben.",
            )
            return

        self.current_index = image_number - 1
        self.show_current_image()

    def validate_number(self, value):
        return value.isdigit() or value == ""

    def rotate_crop_box(self, path, angle):
        if path not in self.crop_map:
            return

        x1, y1, x2, y2 = self.crop_map[path]

        left = min(x1, x2)
        top = min(y1, y2)
        right = max(x1, x2)
        bottom = max(y1, y2)

        current_rotation = self.rotation_map.get(path, 0)

        original_w = self.current_pil_image.width
        original_h = self.current_pil_image.height

        if current_rotation in (0, 180):
            current_w = original_w
            current_h = original_h
        else:
            current_w = original_h
            current_h = original_w

        if angle == 90:
            new_left = top
            new_top = current_w - right
            new_right = bottom
            new_bottom = current_w - left

        elif angle == 270:
            new_left = current_h - bottom
            new_top = left
            new_right = current_h - top
            new_bottom = right

        elif angle == 180:
            new_left = current_w - right
            new_top = current_h - bottom
            new_right = current_w - left
            new_bottom = current_h - top

        else:
            return

        self.crop_map[path] = (new_left, new_top, new_right, new_bottom)

    def rotate_right(self, event=None):

        if not self.image_files:
            return

        self.progress["value"] = 0
        self.lbl_progress.config(text="")

        path = self.image_files[self.current_index]

        current_rotation = self.rotation_map.get(path, 0)
        new_rotation = (current_rotation + 270) % 360

        self.rotate_crop_box(path, 270)
        self.rotation_map[path] = new_rotation

        self.update_image_preview()

    def rotate_left(self, event=None):

        if not self.image_files:
            return

        self.progress["value"] = 0
        self.lbl_progress.config(text="")

        path = self.image_files[self.current_index]

        current_rotation = self.rotation_map.get(path, 0)
        new_rotation = (current_rotation + 90) % 360

        self.rotate_crop_box(path, 90)
        self.rotation_map[path] = new_rotation

        self.update_image_preview()

    def rotate_180(self, event=None):

        if not self.image_files:
            return

        self.progress["value"] = 0
        self.lbl_progress.config(text="")

        path = self.image_files[self.current_index]

        current_rotation = self.rotation_map.get(path, 0)
        new_rotation = (current_rotation + 180) % 360

        self.rotate_crop_box(path, 180)
        self.rotation_map[path] = new_rotation

        self.update_image_preview()

    def reset_rotation(self, event=None):

        if not self.image_files:
            return

        path = self.image_files[self.current_index]

        self.rotation_map[path] = 0

        self.update_image_preview()

    def save_images(self):
        changed_images = []

        for path in self.image_files:
            rotation = self.rotation_map.get(path, 0)
            crop = self.crop_map.get(path)

            if rotation != 0 or crop:
                changed_images.append(path)

        if not changed_images:
            messagebox.showinfo("Speichern", "Keine geänderten Bilder vorhanden.")
            return

        answer = messagebox.askyesno(
            "Bestätigung", f"{len(changed_images)} Bilder wirklich überschreiben?"
        )

        if not answer:
            return

        saved_count = 0

        total = len(changed_images)
        self.progress["maximum"] = total
        self.progress["value"] = 0

        try:
            for path in self.image_files:
                rotation = self.rotation_map.get(path, 0)
                crop = self.crop_map.get(path)

                if rotation == 0 and not crop:
                    continue

                image = Image.open(path)
                result = image.copy()

                file_name = os.path.basename(path)
                self.lbl_progress.config(
                    text=f"Speichere Bild {saved_count + 1} von {total}: {file_name}"
                )
                self.root.update_idletasks()

                if rotation != 0:
                    result = result.rotate(rotation, expand=True)

                if crop:
                    x1, y1, x2, y2 = crop

                    left = min(x1, x2)
                    top = min(y1, y2)
                    right = max(x1, x2)
                    bottom = max(y1, y2)

                    if right > left and bottom > top:
                        result = result.crop((left, top, right, bottom))

                result.save(path)

                self.rotation_map[path] = 0
                if path in self.crop_map:
                    del self.crop_map[path]

                saved_count += 1

                self.progress["value"] = saved_count
                self.root.update_idletasks()

            self.progress["value"] = saved_count
            self.lbl_progress.config(text=f"{saved_count} Bilder gespeichert.")
            self.show_current_image()
        except Exception as e:
            messagebox.showerror("Fehler", str(e))

    def on_mouse_down(self, event):
        if not self.image_files:
            return

        self.progress["value"] = 0
        self.lbl_progress.config(text="")

        path = self.image_files[self.current_index]
        saved_crop = self.crop_map.get(path)

        if saved_crop:
            img_x1, img_y1, img_x2, img_y2 = saved_crop

            scale_x = self.display_image_width / self.original_image_width
            scale_y = self.display_image_height / self.original_image_height

            x1 = self.display_image_x + int(img_x1 * scale_x)
            y1 = self.display_image_y + int(img_y1 * scale_y)
            x2 = self.display_image_x + int(img_x2 * scale_x)
            y2 = self.display_image_y + int(img_y2 * scale_y)

            left = min(x1, x2)
            top = min(y1, y2)
            right = max(x1, x2)
            bottom = max(y1, y2)

            if left <= event.x <= right and top <= event.y <= bottom:
                self.dragging_crop = True
                self.drag_offset_x = event.x - left
                self.drag_offset_y = event.y - top
                return

        if self.crop_rect_id is not None:
            self.canvas.delete(self.crop_rect_id)
            self.crop_rect_id = None

        if path in self.crop_map:
            del self.crop_map[path]

        self.dragging_crop = False
        self.crop_end_x = None
        self.crop_end_y = None

        self.crop_start_x = event.x
        self.crop_start_y = event.y

    def on_mouse_drag(self, event):
        if not self.image_files:
            return

        path = self.image_files[self.current_index]

        if self.dragging_crop:
            saved_crop = self.crop_map.get(path)
            if not saved_crop:
                return

            img_x1, img_y1, img_x2, img_y2 = saved_crop

            scale_x = self.display_image_width / self.original_image_width
            scale_y = self.display_image_height / self.original_image_height

            x1 = self.display_image_x + int(img_x1 * scale_x)
            y1 = self.display_image_y + int(img_y1 * scale_y)
            x2 = self.display_image_x + int(img_x2 * scale_x)
            y2 = self.display_image_y + int(img_y2 * scale_y)

            width = x2 - x1
            height = y2 - y1

            new_left = event.x - self.drag_offset_x
            new_top = event.y - self.drag_offset_y
            new_right = new_left + width
            new_bottom = new_top + height

            if self.crop_rect_id is not None:
                self.canvas.delete(self.crop_rect_id)

            self.crop_rect_id = self.canvas.create_rectangle(
                new_left, new_top, new_right, new_bottom, outline="red", width=2
            )

            self.crop_start_x = new_left
            self.crop_start_y = new_top
            self.crop_end_x = new_right
            self.crop_end_y = new_bottom
            return

        if self.crop_start_x is None or self.crop_start_y is None:
            return

        self.crop_end_x = event.x
        self.crop_end_y = event.y

        if self.crop_rect_id is not None:
            self.canvas.delete(self.crop_rect_id)

        self.crop_rect_id = self.canvas.create_rectangle(
            self.crop_start_x,
            self.crop_start_y,
            self.crop_end_x,
            self.crop_end_y,
            outline="red",
            width=2,
        )

    def on_mouse_up(self, event):
        if self.dragging_crop:
            self.dragging_crop = False
        elif self.crop_start_x is None or self.crop_start_y is None:
            return
        else:
            self.crop_end_x = event.x
            self.crop_end_y = event.y

        if self.crop_end_x is None or self.crop_end_y is None:
            return

        path = self.image_files[self.current_index]

        x1 = self.crop_start_x
        y1 = self.crop_start_y
        x2 = self.crop_end_x
        y2 = self.crop_end_y

        x_left = min(x1, x2)
        y_top = min(y1, y2)
        x_right = max(x1, x2)
        y_bottom = max(y1, y2)

        image_left = self.display_image_x
        image_top = self.display_image_y
        image_right = self.display_image_x + self.display_image_width
        image_bottom = self.display_image_y + self.display_image_height

        x_left = max(x_left, image_left)
        y_top = max(y_top, image_top)
        x_right = min(x_right, image_right)
        y_bottom = min(y_bottom, image_bottom)

        if x_right <= x_left or y_bottom <= y_top:
            print("Kein gültiger Zuschneidebereich im Bild.")
            return

        rel_x1 = x_left - self.display_image_x
        rel_y1 = y_top - self.display_image_y
        rel_x2 = x_right - self.display_image_x
        rel_y2 = y_bottom - self.display_image_y

        scale_x = self.original_image_width / self.display_image_width
        scale_y = self.original_image_height / self.display_image_height

        img_x1 = int(rel_x1 * scale_x)
        img_y1 = int(rel_y1 * scale_y)
        img_x2 = int(rel_x2 * scale_x)
        img_y2 = int(rel_y2 * scale_y)

        img_x1 = max(0, min(img_x1, self.original_image_width))
        img_y1 = max(0, min(img_y1, self.original_image_height))
        img_x2 = max(0, min(img_x2, self.original_image_width))
        img_y2 = max(0, min(img_y2, self.original_image_height))

        self.crop_map[path] = (img_x1, img_y1, img_x2, img_y2)


if __name__ == "__main__":
    root = tk.Tk()
    set_window_icon(root)
    root.withdraw()

    splash = show_splash(root)

    def start_app():
        splash.destroy()

        app = VOBildTool(root)
        root.title(APP_TITLE_WITH_VERSION)

        root.deiconify()
        set_window_icon(root)
        root.update_idletasks()

    root.after(3000, start_app)

    try:
        root.mainloop()
    except KeyboardInterrupt:
        root.destroy()
