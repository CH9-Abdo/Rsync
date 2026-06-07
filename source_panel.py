"""
ui/source_panel.py - Source file/folder selection panel with drag-and-drop support.
"""

import os
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFileDialog, QFrame, QSizePolicy,
    QAbstractItemView, QMenu, QAction
)
from PyQt5.QtCore import Qt, pyqtSignal, QMimeData, QUrl
from PyQt5.QtGui import QDragEnterEvent, QDropEvent, QIcon, QFont


class DropZone(QFrame):
    """
    Visual drop target area. Emits files_dropped with a list of local paths
    when files or folders are dragged onto it.
    """
    files_dropped = pyqtSignal(list)  # list[str]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "drop-zone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(100)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)

        icon = QLabel("📂", self)
        icon.setAlignment(Qt.AlignCenter)
        icon.setFont(QFont("", 28))
        icon.setStyleSheet("background: transparent; color: #555;")

        text = QLabel("Drop files or folders here", self)
        text.setAlignment(Qt.AlignCenter)
        text.setStyleSheet("background: transparent; color: #757575; font-size: 13px;")

        sub = QLabel("or use the buttons below", self)
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet("background: transparent; color: #505050; font-size: 11px;")

        layout.addWidget(icon)
        layout.addWidget(text)
        layout.addWidget(sub)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("class", "drop-zone-active")
            self.setStyle(self.style())  # Force style refresh

    def dragLeaveEvent(self, event):
        self.setProperty("class", "drop-zone")
        self.setStyle(self.style())

    def dropEvent(self, event: QDropEvent):
        self.setProperty("class", "drop-zone")
        self.setStyle(self.style())
        paths = [url.toLocalFile() for url in event.mimeData().urls()
                 if url.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
        event.acceptProposedAction()


class SourcePanel(QWidget):
    """
    Panel for selecting source files/folders to transfer.
    Supports drag-and-drop, file dialog, folder dialog, and list management.

    Emits:
        sources_changed(list[str]) – whenever the source list changes
    """
    sources_changed = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Header
        hdr = QLabel("SOURCE FILES & FOLDERS")
        hdr.setProperty("class", "stat-label")
        layout.addWidget(hdr)

        # Drop zone
        self.drop_zone = DropZone()
        self.drop_zone.files_dropped.connect(self.add_paths)
        layout.addWidget(self.drop_zone)

        # Button row
        btn_row = QHBoxLayout()

        self.btn_add_files = QPushButton("➕ Add Files")
        self.btn_add_files.setProperty("class", "primary")
        self.btn_add_files.clicked.connect(self._pick_files)
        btn_row.addWidget(self.btn_add_files)

        self.btn_add_folder = QPushButton("📁 Add Folder")
        self.btn_add_folder.clicked.connect(self._pick_folder)
        btn_row.addWidget(self.btn_add_folder)

        self.btn_clear = QPushButton("🗑 Clear")
        self.btn_clear.setProperty("class", "danger")
        self.btn_clear.clicked.connect(self.clear)
        btn_row.addWidget(self.btn_clear)

        layout.addLayout(btn_row)

        # Source list
        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._context_menu)
        self.list_widget.setMinimumHeight(140)
        self.list_widget.setToolTip("Right-click to remove selected items")
        layout.addWidget(self.list_widget)

        # Summary label
        self.lbl_summary = QLabel("No files selected")
        self.lbl_summary.setProperty("class", "subheading")
        layout.addWidget(self.lbl_summary)

    # ── Public API ─────────────────────────────────────────────────────────────
    def get_sources(self) -> list[str]:
        paths = []
        for i in range(self.list_widget.count()):
            paths.append(self.list_widget.item(i).data(Qt.UserRole))
        return paths

    def add_paths(self, paths: list[str]):
        existing = set(self.get_sources())
        added = 0
        for path in paths:
            path = os.path.normpath(path)
            if path not in existing and os.path.exists(path):
                existing.add(path)
                icon = "📁" if os.path.isdir(path) else "📄"
                item = QListWidgetItem(f"{icon}  {path}")
                item.setData(Qt.UserRole, path)
                item.setToolTip(path)
                self.list_widget.addItem(item)
                added += 1
        if added:
            self._update_summary()
            self.sources_changed.emit(self.get_sources())

    def clear(self):
        self.list_widget.clear()
        self._update_summary()
        self.sources_changed.emit([])

    # ── Private Methods ────────────────────────────────────────────────────────
    def _pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select Files", os.path.expanduser("~"),
            "All Files (*)"
        )
        if paths:
            self.add_paths(paths)

    def _pick_folder(self):
        path = QFileDialog.getExistingDirectory(
            self, "Select Folder", os.path.expanduser("~"),
            QFileDialog.ShowDirsOnly
        )
        if path:
            self.add_paths([path])

    def _context_menu(self, pos):
        items = self.list_widget.selectedItems()
        if not items:
            return
        menu = QMenu(self)
        act_remove = QAction(f"Remove {len(items)} item(s)", self)
        act_remove.triggered.connect(self._remove_selected)
        menu.addAction(act_remove)
        menu.exec_(self.list_widget.mapToGlobal(pos))

    def _remove_selected(self):
        for item in self.list_widget.selectedItems():
            self.list_widget.takeItem(self.list_widget.row(item))
        self._update_summary()
        self.sources_changed.emit(self.get_sources())

    def _update_summary(self):
        count = self.list_widget.count()
        if count == 0:
            self.lbl_summary.setText("No files selected")
        else:
            total_size = 0
            for i in range(count):
                p = self.list_widget.item(i).data(Qt.UserRole)
                try:
                    if os.path.isfile(p):
                        total_size += os.path.getsize(p)
                    elif os.path.isdir(p):
                        for dirpath, _, filenames in os.walk(p):
                            for fn in filenames:
                                try:
                                    total_size += os.path.getsize(
                                        os.path.join(dirpath, fn))
                                except OSError:
                                    pass
                except OSError:
                    pass
            from utils import format_size
            self.lbl_summary.setText(
                f"{count} item{'s' if count > 1 else ''} selected  •  "
                f"~{format_size(total_size)}"
            )
