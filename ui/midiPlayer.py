import os
import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox

from modules import configuration
from ui import customTheme
from ui.widget.tooltip import ToolTip


class MidiLibrarySelector(ctk.CTkFrame):
    """
    Searchable, sortable MIDI file library widget.
    Exposes a drop-in compatibility API (.get, .set, .cget('values'), .configure(values=...))
    so existing code referencing MidiPlayerTab.filePathEntry continues to work seamlessly.
    """

    def __init__(self, master, theme, on_select=None, on_browse=None, on_import_sheet=None, on_refresh=None):
        super().__init__(master, fg_color="transparent")
        self._theme = theme
        self._on_select = on_select
        self._all_paths = []
        self._selected_path = ""
        self._item_buttons = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Row 0: Header + Action Buttons
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        header.grid_columnconfigure(0, weight=1)

        self.selectedLabel = ctk.CTkLabel(
            header,
            text="MIDI Library (Nenhum selecionado)",
            fg_color="transparent",
            font=customTheme.globalFont14,
            text_color=theme["TextColor"],
            anchor="w",
        )
        self.selectedLabel.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        btnFrame = ctk.CTkFrame(header, fg_color="transparent")
        btnFrame.grid(row=0, column=1, sticky="e")

        self.importSheetButton = ctk.CTkButton(
            btnFrame,
            text="Text Sheet",
            width=90,
            height=28,
            command=on_import_sheet,
            font=customTheme.globalFont14,
            fg_color=theme["ButtonColor"],
            hover_color=theme["ButtonHoverColor"],
            text_color=theme["TextColor"],
            text_color_disabled=theme["TextColorDisabled"],
        )
        self.importSheetButton.grid(row=0, column=0, padx=(0, 6))
        ToolTip.CreateToolTip(
            self.importSheetButton,
            text="Importar partitura em texto (QWERTY)\nEx: playpianosheets.com, Virtual Piano",
        )

        self.selectFileButton = ctk.CTkButton(
            btnFrame,
            text="Select File",
            width=90,
            height=28,
            command=on_browse,
            font=customTheme.globalFont14,
            fg_color=theme["ButtonColor"],
            hover_color=theme["ButtonHoverColor"],
            text_color=theme["TextColor"],
            text_color_disabled=theme["TextColorDisabled"],
        )
        self.selectFileButton.grid(row=0, column=1, padx=(0, 6))
        ToolTip.CreateToolTip(self.selectFileButton, text="Select MIDI File (.mid | .midi)")

        self.refreshButton = ctk.CTkButton(
            btnFrame,
            image=customTheme.resetImageCTk,
            text="",
            width=30,
            height=28,
            command=on_refresh,
            font=customTheme.globalFont14,
            fg_color=theme["ButtonColor"],
            hover_color=theme["ButtonHoverColor"],
            text_color=theme["TextColor"],
        )
        self.refreshButton.grid(row=0, column=2)
        ToolTip.CreateToolTip(self.refreshButton, text="Atualizar lista de MIDIs baixados")

        # Row 1: Search & Sort
        filterRow = ctk.CTkFrame(self, fg_color="transparent")
        filterRow.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        filterRow.grid_columnconfigure(0, weight=1)

        self.searchVar = tk.StringVar()
        self.searchVar.trace_add("write", lambda *_: self._render_list())

        self.searchEntry = ctk.CTkEntry(
            filterRow,
            textvariable=self.searchVar,
            placeholder_text="Pesquisar MIDI...",
            height=28,
            font=customTheme.globalFont14,
            fg_color=theme["OptionBackColor"],
            border_color=theme["SpeedValueBoxBorderColor"],
            text_color=theme["TextColor"],
        )
        self.searchEntry.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.sortMenu = ctk.CTkOptionMenu(
            filterRow,
            width=125,
            height=28,
            values=["A-Z", "Z-A", "Mais Recentes"],
            font=customTheme.globalFont14,
            dropdown_font=customTheme.globalFont14,
            command=lambda _: self._render_list(),
            fg_color=theme["OptionBackColor"],
            dropdown_fg_color=theme["OptionDropdownBackground"],
            button_color=theme["OptionDropdownButtonColor"],
            button_hover_color=theme["OptionDropdownButtonHoverColor"],
            text_color=theme["TextColor"],
        )
        self.sortMenu.set("A-Z")
        self.sortMenu.grid(row=0, column=1, sticky="e")

        # Row 2: Scrollable list
        self.listFrame = ctk.CTkScrollableFrame(
            self,
            height=105,
            fg_color=theme["ConsoleBackground"],
            corner_radius=6,
        )
        self.listFrame.grid(row=2, column=0, sticky="nsew")
        self.listFrame.grid_columnconfigure(0, weight=1)

    def _display_name(self, path: str) -> str:
        if not path or path == "None":
            return "Nenhum selecionado"
        return os.path.basename(path)

    def _get_sorted_filtered_paths(self):
        query = self.searchVar.get().strip().lower()
        items = [p for p in self._all_paths if p and p != "None"]
        if query:
            items = [p for p in items if query in os.path.basename(p).lower()]

        mode = self.sortMenu.get()
        if mode == "A-Z":
            items.sort(key=lambda p: os.path.basename(p).lower())
        elif mode == "Z-A":
            items.sort(key=lambda p: os.path.basename(p).lower(), reverse=True)
        elif mode == "Mais Recentes":
            def safe_mtime(p):
                try:
                    return os.path.getmtime(p)
                except OSError:
                    return 0
            items.sort(key=safe_mtime, reverse=True)
        return items

    def _render_list(self):
        for widget in self.listFrame.winfo_children():
            widget.destroy()
        self._item_buttons.clear()

        items = self._get_sorted_filtered_paths()
        if not items:
            emptyText = "Nenhum MIDI encontrado." if self.searchVar.get().strip() else "Nenhum MIDI na biblioteca."
            ctk.CTkLabel(
                self.listFrame,
                text=emptyText,
                font=customTheme.globalFont12,
                text_color=self._theme["TextColorDisabled"],
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=6, pady=6)
            return

        for idx, path in enumerate(items):
            is_selected = path == self._selected_path
            fg = self._theme["ButtonColor"] if is_selected else "transparent"
            hover = self._theme["ButtonHoverColor"] if is_selected else self._theme["OptionBackColor"]
            btn = ctk.CTkButton(
                self.listFrame,
                text=self._display_name(path),
                anchor="w",
                height=26,
                corner_radius=4,
                font=customTheme.globalFont12,
                fg_color=fg,
                hover_color=hover,
                text_color=self._theme["TextColor"],
                command=lambda p=path: self._handle_click(p),
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=2, pady=1)
            self._item_buttons[path] = btn

    def _handle_click(self, path: str):
        self.set(path)
        if self._on_select:
            self._on_select(path)

    # Compatibility API matching CTkOptionMenu
    def get(self) -> str:
        return self._selected_path

    def set(self, value: str):
        self._selected_path = value or ""
        name = self._display_name(self._selected_path)
        if len(name) > 34:
            name = name[:31] + "..."
        self.selectedLabel.configure(text=f"MIDI: {name}")
        self._render_list()

    def cget(self, attribute_name: str):
        if attribute_name == "values":
            return list(self._all_paths)
        return super().cget(attribute_name)

    def configure(self, require_redraw=False, **kwargs):
        if "values" in kwargs:
            vals = kwargs.pop("values")
            if isinstance(vals, str):
                vals = [vals] if vals else []
            # Deduplicate preserving order
            seen = set()
            cleaned = []
            for v in vals:
                if v and v != "None" and v not in seen:
                    seen.add(v)
                    cleaned.append(v)
            self._all_paths = cleaned
            self._render_list()
        if kwargs:
            super().configure(require_redraw=require_redraw, **kwargs)


class QwertySheetImporterDialog(ctk.CTkToplevel):
    """Dialog to paste or load a QWERTY piano sheet (e.g. playpianosheets.com) and convert it to MIDI."""

    def __init__(self, master, theme, on_import):
        super().__init__(master)
        self._on_import = on_import
        self.title("Importar Partitura em Texto (QWERTY)")
        self.geometry("540x440")
        self.minsize(460, 380)
        self.configure(fg_color=theme["BackgroundColor"])
        self.transient(master)
        self.grab_set()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Row 0: Title & BPM
        metaFrame = ctk.CTkFrame(self, fg_color="transparent")
        metaFrame.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        metaFrame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            metaFrame, text="Nome:", font=customTheme.globalFont14, text_color=theme["TextColor"]
        ).grid(row=0, column=0, padx=(0, 6))

        self.titleEntry = ctk.CTkEntry(
            metaFrame,
            placeholder_text="Ex: River Flows in You",
            font=customTheme.globalFont14,
            fg_color=theme["OptionBackColor"],
            border_color=theme["SpeedValueBoxBorderColor"],
            text_color=theme["TextColor"],
        )
        self.titleEntry.grid(row=0, column=1, sticky="ew", padx=(0, 10))

        ctk.CTkLabel(
            metaFrame, text="BPM:", font=customTheme.globalFont14, text_color=theme["TextColor"]
        ).grid(row=0, column=2, padx=(0, 6))

        self.bpmEntry = ctk.CTkEntry(
            metaFrame,
            width=65,
            font=customTheme.globalFont14,
            fg_color=theme["OptionBackColor"],
            border_color=theme["SpeedValueBoxBorderColor"],
            text_color=theme["TextColor"],
        )
        self.bpmEntry.insert(0, "120")
        self.bpmEntry.grid(row=0, column=3)

        # Row 1: Hint
        ctk.CTkLabel(
            self,
            text="Cole a partitura QWERTY (ex: playpianosheets.com, Virtual Piano). Acordes entre [ ] e pausas com espaço ou |.",
            font=customTheme.globalFont12,
            text_color=theme["TextColorDisabled"],
            anchor="w",
            wraplength=500,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))

        # Row 2: Textbox
        self.sheetTextbox = ctk.CTkTextbox(
            self,
            font=customTheme.globalFont12,
            fg_color=theme["ConsoleBackground"],
            text_color=theme["TextColor"],
            wrap="word",
        )
        self.sheetTextbox.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 10))

        # Row 3: Action buttons
        actionFrame = ctk.CTkFrame(self, fg_color="transparent")
        actionFrame.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))
        actionFrame.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            actionFrame,
            text="Abrir .txt",
            width=100,
            command=self._load_txt,
            font=customTheme.globalFont14,
            fg_color=theme["ButtonColor"],
            hover_color=theme["ButtonHoverColor"],
            text_color=theme["TextColor"],
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            actionFrame,
            text="Cancelar",
            width=90,
            command=self.destroy,
            font=customTheme.globalFont14,
            fg_color=theme["OptionBackColor"],
            hover_color=theme["ButtonHoverColor"],
            text_color=theme["TextColor"],
        ).grid(row=0, column=2, padx=(0, 8))

        ctk.CTkButton(
            actionFrame,
            text="Converter e Carregar",
            width=160,
            command=self._submit,
            font=customTheme.globalFont14,
            fg_color=theme["PlayColor"],
            hover_color=theme["PlayColorHover"],
            text_color=theme["TextColor"],
        ).grid(row=0, column=3)

    def _load_txt(self):
        path = filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            self.sheetTextbox.delete("1.0", "end")
            self.sheetTextbox.insert("1.0", content)
            if not self.titleEntry.get().strip():
                base = os.path.splitext(os.path.basename(path))[0]
                self.titleEntry.insert(0, base)
            from modules.midiHandler import sheetParser
            detected = sheetParser.detect_bpm(content, default_bpm=120)
            self.bpmEntry.delete(0, "end")
            self.bpmEntry.insert(0, str(detected))
        except Exception as e:
            messagebox.showerror("Erro ao ler arquivo", str(e), parent=self)

    def _submit(self):
        sheetText = self.sheetTextbox.get("1.0", "end").strip()
        if not sheetText:
            messagebox.showwarning("Partitura vazia", "Cole uma partitura em texto antes de converter.", parent=self)
            return

        title = self.titleEntry.get().strip() or "qwerty_sheet"
        try:
            bpm = int(self.bpmEntry.get().strip())
        except ValueError:
            bpm = 120

        try:
            self._on_import(sheetText, title, bpm)
            self.destroy()
        except Exception as e:
            messagebox.showerror("Erro na conversão", str(e), parent=self)


class MidiPlayerTab(ctk.CTkFrame):
    def __init__(self, master):
        from modules.functions import midiPlayerFunctions
        from modules.functions import mainFunctions
        from modules.functions import settingsFunctions
        super().__init__(master)
        customTheme.initializeFonts()

        theme = customTheme.activeThemeData["Theme"]["MidiPlayer"]

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.midiFrame = ctk.CTkFrame(
            self,
            corner_radius=0,
            fg_color=theme["BackgroundColor"],
        )
        self.midiFrame.grid(row=0, column=0, sticky="nsew")
        self.midiFrame.grid_columnconfigure(0, weight=1)
        self.midiFrame.grid_rowconfigure(1, weight=1)  # Only MIDI Library expands vertically
        self.midiFrame.grid_rowconfigure(2, weight=0)  # Keep toggles + console compact and aligned

        # --- SECTION 0: MIDI OUTPUT DEVICE ---
        outputSection = ctk.CTkFrame(self.midiFrame, fg_color="transparent")
        outputSection.grid(row=0, column=0, sticky="ew", padx=20, pady=(12, 6))
        outputSection.grid_columnconfigure(0, weight=1)

        outputHeader = ctk.CTkFrame(outputSection, fg_color="transparent")
        outputHeader.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        outputHeader.grid_columnconfigure(0, weight=1)

        self.outputDeviceLabel = ctk.CTkLabel(
            outputHeader, text="MIDI Output Device", fg_color="transparent", font=customTheme.globalFont14,
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"], anchor="w"
        )
        self.outputDeviceLabel.grid(row=0, column=0, sticky="w")

        self.midiToggleSwitch = ctk.CTkSwitch(
            outputHeader, text="Use MIDI Output", command=midiPlayerFunctions.switchUseMIDI,
            variable=midiPlayerFunctions.switchUseMIDIvar, font=customTheme.globalFont14,
            onvalue="on", offvalue="off", fg_color=theme["SwitchDisabled"],
            progress_color=theme["SwitchEnabled"], button_color=theme["SwitchCircle"],
            button_hover_color=theme["SwitchCircleHovered"], text_color=theme["TextColor"],
            text_color_disabled=theme["TextColorDisabled"]
        )
        self.midiToggleSwitch.grid(row=0, column=1, sticky="e")
        ToolTip.CreateToolTip(self.midiToggleSwitch, text='Simulates MIDI signals to the\nselected MIDI Output Device\n\nNOTE: Having this enabled won\'t simulate\nQWERTY Keys for you if you\'re looking to macro.')

        outputControls = ctk.CTkFrame(outputSection, fg_color="transparent")
        outputControls.grid(row=1, column=0, sticky="ew")
        outputControls.grid_columnconfigure(0, weight=1)

        self.outputDeviceDropdown = ctk.CTkOptionMenu(
            outputControls, values=["Loading..."], font=customTheme.globalFont14,
            dropdown_font=customTheme.globalFont14, command=None,
            fg_color=theme["OptionBackColor"], dropdown_fg_color=theme["OptionDropdownBackground"],
            button_color=theme["OptionDropdownButtonColor"], button_hover_color=theme["OptionDropdownButtonHoverColor"],
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"]
        )
        self.outputDeviceDropdown.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.__class__.outputDeviceDropdown = self.outputDeviceDropdown
        self.__class__.midiToggleSwitch = self.midiToggleSwitch
        ToolTip.CreateToolTip(self.outputDeviceDropdown, text='Selected MIDI Output Device')

        self.refreshOutputDevices = ctk.CTkButton(
            outputControls, image=customTheme.resetImageCTk, text="", width=30,
            command=mainFunctions.refreshOutputDevices, font=customTheme.globalFont14,
            fg_color=theme["ButtonColor"], hover_color=theme["ButtonHoverColor"],
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"]
        )
        self.refreshOutputDevices.grid(row=0, column=1, sticky="e")
        ToolTip.CreateToolTip(self.refreshOutputDevices, text='Refresh MIDI Output Devices List')

        # --- SECTION 1: SEARCHABLE MIDI LIBRARY + QWERTY SHEET IMPORTER ---
        def openSheetImporter():
            QwertySheetImporterDialog(
                self.winfo_toplevel(),
                theme=theme,
                on_import=midiPlayerFunctions.importQwertySheet,
            )

        self.filePathEntry = MidiLibrarySelector(
            self.midiFrame,
            theme=theme,
            on_select=midiPlayerFunctions.switchMidiEvent,
            on_browse=midiPlayerFunctions.selectFile,
            on_import_sheet=openSheetImporter,
            on_refresh=midiPlayerFunctions.loadSavedFile,
        )
        self.filePathEntry.grid(row=1, column=0, sticky="nsew", padx=20, pady=(4, 8))
        self.__class__.filePathEntry = self.filePathEntry
        self.selectFileButton = self.filePathEntry.selectFileButton

        # --- SECTION 2: TOGGLES (LEFT) + CONSOLE (RIGHT) ---
        midSection = ctk.CTkFrame(self.midiFrame, fg_color="transparent")
        midSection.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 8))
        midSection.grid_columnconfigure(0, weight=0)
        midSection.grid_columnconfigure(1, weight=1)
        midSection.grid_rowconfigure(0, weight=1)

        togglesFrame = ctk.CTkFrame(midSection, fg_color="transparent")
        togglesFrame.grid(row=0, column=0, sticky="ns", padx=(0, 14))

        self.sustainToggle = ctk.CTkSwitch(
            togglesFrame, text="Sustain", command=midiPlayerFunctions.switchSustain,
            variable=midiPlayerFunctions.switchSustainvar, font=customTheme.globalFont14,
            onvalue="on", offvalue="off", fg_color=theme["SwitchDisabled"],
            progress_color=theme["SwitchEnabled"], button_color=theme["SwitchCircle"],
            button_hover_color=theme["SwitchCircleHovered"], text_color=theme["TextColor"],
            text_color_disabled=theme["TextColorDisabled"]
        )
        self.sustainToggle.grid(row=0, column=0, sticky="w", pady=(2, 6))
        self.__class__.sustainToggle = self.sustainToggle
        ToolTip.CreateToolTip(self.sustainToggle, text='Simulates Pedal by "Spacebar"\nOnly works on supported games.')

        self.noDoublesToggle = ctk.CTkSwitch(
            togglesFrame, text="No Doubles", command=midiPlayerFunctions.switchNoDoubles,
            variable=midiPlayerFunctions.switchNoDoublesvar, font=customTheme.globalFont14,
            onvalue="on", offvalue="off", fg_color=theme["SwitchDisabled"],
            progress_color=theme["SwitchEnabled"], button_color=theme["SwitchCircle"],
            button_hover_color=theme["SwitchCircleHovered"], text_color=theme["TextColor"],
            text_color_disabled=theme["TextColorDisabled"]
        )
        self.noDoublesToggle.grid(row=1, column=0, sticky="w", pady=(0, 6))
        self.__class__.noDoublesToggle = self.noDoublesToggle
        ToolTip.CreateToolTip(self.noDoublesToggle, text='Prevents double-triggering of keys')

        self.velocityToggle = ctk.CTkSwitch(
            togglesFrame, text="Velocity", command=midiPlayerFunctions.switchVelocity,
            variable=midiPlayerFunctions.switchVelocityvar, font=customTheme.globalFont14,
            onvalue="on", offvalue="off", fg_color=theme["SwitchDisabled"],
            progress_color=theme["SwitchEnabled"], button_color=theme["SwitchCircle"],
            button_hover_color=theme["SwitchCircleHovered"], text_color=theme["TextColor"],
            text_color_disabled=theme["TextColorDisabled"]
        )
        self.velocityToggle.grid(row=2, column=0, sticky="w", pady=(0, 6))
        self.__class__.velocityToggle = self.velocityToggle
        ToolTip.CreateToolTip(self.velocityToggle, text='Simulates how hard a key is pressed by "CTRL"\nwhich affects the loudness of that note\nOnly works on supported games.')

        self.use88KeysToggle = ctk.CTkSwitch(
            togglesFrame, text="88 Keys", command=midiPlayerFunctions.switch88Keys,
            variable=midiPlayerFunctions.switch88Keysvar, font=customTheme.globalFont14,
            onvalue="on", offvalue="off", fg_color=theme["SwitchDisabled"],
            progress_color=theme["SwitchEnabled"], button_color=theme["SwitchCircle"],
            button_hover_color=theme["SwitchCircleHovered"], text_color=theme["TextColor"],
            text_color_disabled=theme["TextColorDisabled"]
        )
        self.use88KeysToggle.grid(row=3, column=0, sticky="w", pady=(0, 2))
        self.__class__.use88KeysToggle = self.use88KeysToggle
        ToolTip.CreateToolTip(self.use88KeysToggle, text='Simulate LowNote and HighNote by "CTRL"\nOnly works on supported games.')

        self.consoleFrame = tk.Frame(
            master=midSection, height=115, bg=theme["ConsoleBackground"]
        )
        self.consoleFrame.grid(row=0, column=1, sticky="nsew")
        self.consoleFrame.pack_propagate(0)
        self.__class__.consoleFrame = self.consoleFrame

        # --- SECTION 3: HOTKEYS (2-COLUMN RESPONSIVE GRID, FIXED SPEEDUP/SLOWDOWN) ---
        hotkeysFrame = ctk.CTkFrame(self.midiFrame, fg_color="transparent")
        hotkeysFrame.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 8))
        hotkeysFrame.grid_columnconfigure(1, weight=1)
        hotkeysFrame.grid_columnconfigure(3, weight=1)

        def makeHotkeyBtn(parent, key_name, default_val, cmd, tip):
            btn = ctk.CTkButton(
                parent,
                text=configuration.configData["hotkeys"].get(key_name, default_val).upper(),
                width=70,
                height=26,
                command=cmd,
                font=customTheme.globalFont14,
                fg_color=theme["HotkeySelectorColor"],
                hover_color=theme["HotkeySelectorHoverColor"],
                text_color=theme["TextColor"],
                text_color_disabled=theme["TextColorDisabled"],
            )
            ToolTip.CreateToolTip(btn, text=tip)
            return btn

        # Left column: Play, Pause, Stop
        ctk.CTkLabel(hotkeysFrame, text="Play:", font=customTheme.globalFont14, text_color=theme["TextColor"]).grid(row=0, column=0, sticky="e", padx=(0, 8), pady=2)
        self.playHotkeyButton = makeHotkeyBtn(hotkeysFrame, "play", "f1", mainFunctions.playHotkeyCommand, "Start Playback Hotkey")
        self.playHotkeyButton.grid(row=0, column=1, sticky="w", pady=2)
        self.__class__.playHotkeyButton = self.playHotkeyButton

        ctk.CTkLabel(hotkeysFrame, text="Pause:", font=customTheme.globalFont14, text_color=theme["TextColor"]).grid(row=1, column=0, sticky="e", padx=(0, 8), pady=2)
        self.pauseHotkeyButton = makeHotkeyBtn(hotkeysFrame, "pause", "f2", mainFunctions.pauseHotkeyCommand, "Pause Playback Hotkey")
        self.pauseHotkeyButton.grid(row=1, column=1, sticky="w", pady=2)
        self.__class__.pauseHotkeyButton = self.pauseHotkeyButton

        ctk.CTkLabel(hotkeysFrame, text="Stop:", font=customTheme.globalFont14, text_color=theme["TextColor"]).grid(row=2, column=0, sticky="e", padx=(0, 8), pady=2)
        self.stopHotkeyButton = makeHotkeyBtn(hotkeysFrame, "stop", "f3", mainFunctions.stopHotkeyCommand, "Stop Playback Hotkey")
        self.stopHotkeyButton.grid(row=2, column=1, sticky="w", pady=2)
        self.__class__.stopHotkeyButton = self.stopHotkeyButton

        # Right column: Speed Up & Slow Down (FIXED!)
        ctk.CTkLabel(hotkeysFrame, text="Speed Up:", font=customTheme.globalFont14, text_color=theme["TextColor"]).grid(row=0, column=2, sticky="e", padx=(16, 8), pady=2)
        self.speedUpHotkeyButton = makeHotkeyBtn(hotkeysFrame, "speedup", "f4", mainFunctions.speedUpHotkeyCommand, "Speed-up Playback Hotkey")
        self.speedUpHotkeyButton.grid(row=0, column=3, sticky="w", pady=2)
        self.__class__.speedUpHotkeyButton = self.speedUpHotkeyButton

        ctk.CTkLabel(hotkeysFrame, text="Slow Down:", font=customTheme.globalFont14, text_color=theme["TextColor"]).grid(row=1, column=2, sticky="e", padx=(16, 8), pady=2)
        self.slowHotkeyButton = makeHotkeyBtn(hotkeysFrame, "slowdown", "f5", mainFunctions.slowHotkeyCommand, "Slow-down Playback Hotkey")
        self.slowHotkeyButton.grid(row=1, column=3, sticky="w", pady=2)
        self.__class__.slowHotkeyButton = self.slowHotkeyButton

        # --- SECTION 4: PITCH & KEY TRANSPOSE ---
        pitchSection = ctk.CTkFrame(self.midiFrame, fg_color="transparent")
        pitchSection.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 8))
        pitchSection.grid_columnconfigure(1, weight=1)
        pitchSection.grid_columnconfigure(3, weight=1)

        _initPitchOffset = configuration.configData.get("midiPlayer", {}).get("pitchOffset", 0)
        _pitchOffsetMap = {-24: "Lowest", -12: "Low", 0: "Middle", 12: "High", 24: "Highest"}
        _initPitchLabel = _pitchOffsetMap.get(_initPitchOffset, "Middle")

        _initTransposeOffset = configuration.configData.get("midiPlayer", {}).get("transposeOffset", 0)
        _keyNames = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        _initKeyLabel = _keyNames[_initTransposeOffset % 12] if 0 <= _initTransposeOffset <= 11 else "C"

        self.pitchLabel = ctk.CTkLabel(pitchSection, text="Pitch:", font=customTheme.globalFont14, text_color=theme["TextColor"])
        self.pitchLabel.grid(row=0, column=0, sticky="w", padx=(0, 8))

        self.pitchDropdown = ctk.CTkOptionMenu(
            pitchSection, width=120, values=["Lowest", "Low", "Middle", "High", "Highest"],
            font=customTheme.globalFont14, dropdown_font=customTheme.globalFont14,
            command=midiPlayerFunctions.changePitch,
            fg_color=theme["OptionBackColor"], dropdown_fg_color=theme["OptionDropdownBackground"],
            button_color=theme["OptionDropdownButtonColor"], button_hover_color=theme["OptionDropdownButtonHoverColor"],
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"]
        )
        self.pitchDropdown.set(_initPitchLabel)
        self.pitchDropdown.grid(row=0, column=1, sticky="w")
        self.__class__.pitchDropdown = self.pitchDropdown
        ToolTip.CreateToolTip(self.pitchDropdown, text='Shift playback pitch by octaves\nLowest=-2oct  Low=-1oct  Middle=default\nHigh=+1oct  Highest=+2oct')

        self.keyTransposeLabel = ctk.CTkLabel(pitchSection, text="Key:", font=customTheme.globalFont14, text_color=theme["TextColor"])
        self.keyTransposeLabel.grid(row=0, column=2, sticky="e", padx=(16, 8))

        self.keyTransposeDropdown = ctk.CTkOptionMenu(
            pitchSection, width=85,
            values=_keyNames,
            font=customTheme.globalFont14, dropdown_font=customTheme.globalFont14,
            command=midiPlayerFunctions.changeTranspose,
            fg_color=theme["OptionBackColor"], dropdown_fg_color=theme["OptionDropdownBackground"],
            button_color=theme["OptionDropdownButtonColor"], button_hover_color=theme["OptionDropdownButtonHoverColor"],
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"]
        )
        self.keyTransposeDropdown.set(_initKeyLabel)
        self.keyTransposeDropdown.grid(row=0, column=3, sticky="w")
        self.__class__.keyTransposeDropdown = self.keyTransposeDropdown
        ToolTip.CreateToolTip(self.keyTransposeDropdown, text='Transpose playback by semitones\nC = no transpose (default)')

        # --- SECTION 5: FINGER LIMIT & SPEED SLIDERS ---
        slidersFrame = ctk.CTkFrame(self.midiFrame, fg_color="transparent")
        slidersFrame.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 8))
        slidersFrame.grid_columnconfigure(1, weight=1)

        _pianoInitLimit = configuration.configData.get("midiPlayer", {}).get("fingerLimit", 11)
        _pianoInitDisplay = "∞" if _pianoInitLimit > 10 else str(_pianoInitLimit)

        self.fingerLimitLabel = ctk.CTkLabel(slidersFrame, text="Fingers", font=customTheme.globalFont14, text_color=theme["TextColor"])
        self.fingerLimitLabel.grid(row=0, column=0, sticky="w", padx=(0, 10), pady=3)

        self.fingerLimitSlider = ctk.CTkSlider(
            slidersFrame, from_=1, to=11, number_of_steps=10,
            command=lambda value: settingsFunctions.changePianoFingerLimit(value),
            fg_color=theme["SpeedSliderBackColor"], progress_color=theme["SpeedSliderFillColor"],
            button_color=theme["SpeedSliderCircleColor"], button_hover_color=theme["SpeedSliderCircleHoverColor"]
        )
        self.fingerLimitSlider.grid(row=0, column=1, sticky="ew", padx=(0, 10), pady=3)
        self.fingerLimitSlider.set(_pianoInitLimit)
        self.__class__.fingerLimitSlider = self.fingerLimitSlider
        ToolTip.CreateToolTip(self.fingerLimitSlider, text='Max simultaneous keys (1-10)\nSlide past 10 for No Limit (∞)')

        self.fingerLimitValueLabel = ctk.CTkLabel(
            slidersFrame, text=_pianoInitDisplay, width=50, font=customTheme.globalFont14,
            fg_color=theme["SpeedValueBoxBackColor"], text_color=theme["TextColor"], corner_radius=6
        )
        self.fingerLimitValueLabel.grid(row=0, column=2, padx=(0, 8), pady=3)
        self.__class__.fingerLimitValueLabel = self.fingerLimitValueLabel

        self.resetFingerLimitButton = ctk.CTkButton(
            slidersFrame, image=customTheme.resetImageCTk, text="", width=30,
            command=lambda: (self.fingerLimitSlider.set(11), settingsFunctions.changePianoFingerLimit(11)),
            font=customTheme.globalFont14, fg_color=theme["ButtonColor"],
            hover_color=theme["ButtonHoverColor"], text_color=theme["TextColor"]
        )
        self.resetFingerLimitButton.grid(row=0, column=3, pady=3)
        ToolTip.CreateToolTip(self.resetFingerLimitButton, text='Reset Finger Limit to ∞')

        self.speedTextTitle = ctk.CTkLabel(slidersFrame, text="Speed", font=customTheme.globalFont14, text_color=theme["TextColor"])
        self.speedTextTitle.grid(row=1, column=0, sticky="w", padx=(0, 10), pady=3)

        self.speedSlider = ctk.CTkSlider(
            slidersFrame, from_=1, to=500,
            command=lambda value: settingsFunctions.updateFromSlider("midiSpeedController", value),
            fg_color=theme["SpeedSliderBackColor"], progress_color=theme["SpeedSliderFillColor"],
            button_color=theme["SpeedSliderCircleColor"], button_hover_color=theme["SpeedSliderCircleHoverColor"]
        )
        self.speedSlider.grid(row=1, column=1, sticky="ew", padx=(0, 10), pady=3)
        self.__class__.speedSlider = self.speedSlider
        self.speedSlider.set(100)
        ToolTip.CreateToolTip(self.speedSlider, text='Playback Speed')

        self.speedValueEntry = ctk.CTkEntry(
            slidersFrame, placeholder_text="100", width=50,
            fg_color=theme["SpeedValueBoxBackColor"], font=customTheme.globalFont14,
            border_color=theme["SpeedValueBoxBorderColor"], text_color=theme["TextColor"]
        )
        self.speedValueEntry.grid(row=1, column=2, padx=(0, 8), pady=3)
        self.__class__.speedValueEntry = self.speedValueEntry
        self.speedValueEntry.insert(0, "100")
        ToolTip.CreateToolTip(self.speedValueEntry, text='Speed Value')

        self.resetSpeedButton = ctk.CTkButton(
            slidersFrame, image=customTheme.resetImageCTk, text="", width=30,
            command=lambda: settingsFunctions.resetControl("midiSpeedController"),
            font=customTheme.globalFont14, fg_color=theme["ButtonColor"],
            hover_color=theme["ButtonHoverColor"], text_color=theme["TextColor"]
        )
        self.resetSpeedButton.grid(row=1, column=3, pady=3)
        ToolTip.CreateToolTip(self.resetSpeedButton, text='Reset Speed')

        self.speedValueEntry.bind("<FocusOut>", lambda value: settingsFunctions.updateFromEntry("midiSpeedController", value))
        self.speedValueEntry.bind("<KeyRelease>", lambda value: settingsFunctions.updateFromEntry("midiSpeedController", value))
        self.speedSlider.bind("<ButtonRelease-1>", lambda value: settingsFunctions.updateFromEntry("midiSpeedController", value))

        # --- SECTION 6: PLAYBACK BUTTONS & TIMELINE ---
        playbackFrame = ctk.CTkFrame(self.midiFrame, fg_color="transparent")
        playbackFrame.grid(row=6, column=0, sticky="ew", padx=20, pady=(4, 14))
        playbackFrame.grid_columnconfigure(2, weight=1)

        self.playButton = ctk.CTkButton(
            playbackFrame, text="Play", fg_color=theme["PlayColor"], width=85,
            command=midiPlayerFunctions.playButton, font=customTheme.globalFont14,
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"],
            hover_color=theme["PlayColorHover"]
        )
        self.playButton.grid(row=0, column=0, padx=(0, 8))
        self.__class__.playButton = self.playButton
        ToolTip.CreateToolTip(self.playButton, text='Start Playback')

        self.stopButton = ctk.CTkButton(
            playbackFrame, text="Stop", fg_color=theme["StopColorDisabled"], width=85,
            state="disabled", command=midiPlayerFunctions.stopPlayback, font=customTheme.globalFont14,
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"],
            hover_color=theme["StopColorHover"]
        )
        self.stopButton.grid(row=0, column=1)
        self.__class__.stopButton = self.stopButton

        self.timelineText = "0:00:00 / 0:00:00" if configuration.configData['appUI']['timestamp'] else "X:XX:XX / 0:00:00"
        self.timelineIndicator = ctk.CTkLabel(
            playbackFrame, text=self.timelineText, fg_color="transparent", font=customTheme.globalFont14,
            text_color=theme["TextColor"], text_color_disabled=theme["TextColorDisabled"]
        )
        self.timelineIndicator.grid(row=0, column=2, sticky="e")
        self.__class__.timelineIndicator = self.timelineIndicator

        mainFunctions.insertConsoleText("Hello! :)", ignoreConsoleCheck=False)
