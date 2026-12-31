# Palette Recolo Plagin v1.9 - Krita Python plugin
# Pure Python / Krita API implementation; no Pillow or NumPy dependency.

import colorsys
from collections import Counter
from krita import Extension, Krita
from PyQt5.QtWidgets import (
    QMessageBox, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QComboBox, QSpinBox, QFrame, QColorDialog, QFileDialog, QScrollArea
)
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor, QImage


EXTRACTED_COLORS = []  # exact RGB colors with occurrence counts

PALETTE = [
    (57, 45, 84), (101, 81, 123), (161, 109, 145),
    (217, 155, 155), (244, 201, 154), (245, 229, 181),
    (113, 141, 130), (56, 93, 99), (38, 59, 76),
    (184, 95, 101), (226, 139, 97), (214, 185, 94),
    (139, 158, 176), (184, 184, 198), (236, 230, 222),
]


class PaletteRecolorStudio(Extension):
    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        action = window.createAction(
            "palette_recolor_studio", "Palette Recolo Plagin v1.9...", "tools"
        )
        action.triggered.connect(self.run)

        reference_action = window.createAction(
            "palette_reference_recolor",
            "Reference Recolor — окремий інструмент...",
            "tools"
        )
        reference_action.triggered.connect(self.run_reference_recolor)

    def _parent(self):
        window = Krita.instance().activeWindow()
        return window.qwindow() if window else None

    def run(self):
        dialog = QDialog(self._parent())
        dialog.setWindowTitle("Palette Recolo Plagin v1.9")
        dialog.setMinimumWidth(440)

        layout = QVBoxLayout(dialog)
        intro = QLabel("Створи палітру з усього зображення або використовуй поточну. Великі палітри можна гортати.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        palette_title = QLabel("Поточна палітра")
        palette_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(palette_title)

        # Scrollable swatch area for large palettes.
        swatch_scroll = QScrollArea()
        swatch_scroll.setWidgetResizable(True)
        swatch_scroll.setHorizontalScrollBarPolicy(1)
        swatch_scroll.setVerticalScrollBarPolicy(2)
        swatch_scroll.setMinimumHeight(130)
        swatch_scroll.setMaximumHeight(260)

        swatch_frame = QFrame()
        swatch_layout = QGridLayout(swatch_frame)
        swatch_layout.setSpacing(6)
        swatch_scroll.setWidget(swatch_frame)
        layout.addWidget(swatch_scroll)

        def refresh_swatches():
            while swatch_layout.count():
                item = swatch_layout.takeAt(0)
                widget = item.widget()
                if widget:
                    widget.deleteLater()
            for index, color in enumerate(PALETTE):
                hex_color = "#{:02X}{:02X}{:02X}".format(*color)
                swatch = QFrame()
                swatch.setFixedSize(58, 38)
                swatch.setToolTip(hex_color)
                swatch.setStyleSheet(
                    "QFrame { background-color: %s; border: 1px solid #777; border-radius: 4px; }" % hex_color
                )
                swatch_layout.addWidget(swatch, index // 5, index % 5)

        refresh_swatches()

        extract_row = QHBoxLayout()
        extract_row.addWidget(QLabel("Кількість кольорів:"))
        count_spin = QSpinBox()
        count_spin.setRange(2, 64)
        count_spin.setValue(15)
        extract_row.addWidget(count_spin)
        extract_row.addStretch(1)
        layout.addLayout(extract_row)

        extract_button = QPushButton("Створити палітру з усього зображення")
        layout.addWidget(extract_button)

        detail_title = QLabel("Детальне вилучення кольорів")
        detail_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(detail_title)
        detail_info = QLabel(
            "Обидва режими зчитують точні RGB-значення без кластеризації. "
            "Перший збирає всі унікальні кольори; другий — найчастіші точні кольори."
        )
        detail_info.setWordWrap(True)
        layout.addWidget(detail_info)

        all_colors_button = QPushButton("1. Знайти ВСІ унікальні кольори")
        top_colors_button = QPushButton("2. Детальна палітра — найчастіші точні кольори")
        export_colors_button = QPushButton("Експортувати знайдені кольори (.gpl)")
        layout.addWidget(all_colors_button)
        layout.addWidget(top_colors_button)
        layout.addWidget(export_colors_button)
        detail_status = QLabel("Детальне вилучення ще не виконувалось.")
        detail_status.setWordWrap(True)
        layout.addWidget(detail_status)

        mode_label = QLabel("Режим перефарбування")
        mode_label.setStyleSheet("font-weight: bold;")
        layout.addWidget(mode_label)
        mode_combo = QComboBox()
        mode_combo.addItems([
            "Smooth — зберігати світлоту",
            "Strict — точні кольори палітри",
            "Smooth Limited — обмежені тональні рівні"
        ])
        layout.addWidget(mode_combo)

        levels_row = QHBoxLayout()
        levels_label = QLabel("Кількість тональних рівнів:")
        levels_combo = QComboBox()
        levels_combo.addItems(["2", "4", "6", "8", "12", "16", "24", "32", "48", "64"])
        levels_combo.setCurrentText("6")
        levels_row.addWidget(levels_label)
        levels_row.addWidget(levels_combo)
        levels_row.addStretch(1)
        layout.addLayout(levels_row)
        levels_label.setEnabled(False)
        levels_combo.setEnabled(False)

        def update_levels_control(index):
            enabled = (index == 2)
            levels_label.setEnabled(enabled)
            levels_combo.setEnabled(enabled)

        mode_combo.currentIndexChanged.connect(update_levels_control)

        tint_title = QLabel("Перефарбування одним кольором")
        tint_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(tint_title)
        tint_description = QLabel(
            "Вибери базовий колір — зображення отримає його відтінки, "
            "зберігаючи світлі й темні ділянки."
        )
        tint_description.setWordWrap(True)
        layout.addWidget(tint_description)

        tint_color = {"value": QColor(80, 145, 210)}
        tint_row = QHBoxLayout()
        tint_preview = QFrame()
        tint_preview.setFixedSize(42, 28)
        tint_preview.setStyleSheet(
            "background-color: %s; border: 1px solid #777; border-radius: 4px;"
            % tint_color["value"].name()
        )
        choose_tint_button = QPushButton("Вибрати базовий колір...")
        tint_row.addWidget(tint_preview)
        tint_row.addWidget(choose_tint_button)
        tint_row.addStretch(1)
        layout.addLayout(tint_row)

        def choose_tint():
            chosen = QColorDialog.getColor(tint_color["value"], dialog, "Вибери базовий колір")
            if chosen.isValid():
                tint_color["value"] = chosen
                tint_preview.setStyleSheet(
                    "background-color: %s; border: 1px solid #777; border-radius: 4px;"
                    % chosen.name()
                )
        choose_tint_button.clicked.connect(choose_tint)

        tint_apply_button = QPushButton("Перефарбувати в цей колір та його відтінки")
        layout.addWidget(tint_apply_button)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        close_button = QPushButton("Закрити")
        apply_button = QPushButton("Застосувати до активного шару")
        apply_button.setDefault(True)
        button_row.addWidget(close_button)
        button_row.addWidget(apply_button)
        layout.addLayout(button_row)

        extract_button.clicked.connect(
            lambda: self._extract_palette_into_dialog(count_spin.value(), refresh_swatches)
        )
        all_colors_button.clicked.connect(
            lambda: self._extract_exact_colors(None, refresh_swatches, detail_status)
        )
        top_colors_button.clicked.connect(
            lambda: self._extract_exact_colors(count_spin.value(), refresh_swatches, detail_status)
        )
        export_colors_button.clicked.connect(self._export_exact_colors)
        close_button.clicked.connect(dialog.reject)
        apply_button.clicked.connect(
            lambda: self._apply_from_dialog(
                mode_combo.currentIndex(), dialog, int(levels_combo.currentText())
            )
        )
        tint_apply_button.clicked.connect(
            lambda: self._apply_tint_from_dialog(tint_color["value"], dialog)
        )

        dialog.exec_()

    def run_reference_recolor(self):
        """Open Reference Recolor as a standalone tool."""
        dialog = QDialog(self._parent())
        dialog.setWindowTitle("Reference Recolor — Palette Recolo Plagin v1.9")
        dialog.setMinimumWidth(420)
        layout = QVBoxLayout(dialog)

        intro = QLabel(
            "Окремий інструмент для перенесення кольорів із зображення-зразка "
            "на активний шар. Результат створюється на новому шарі."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        reference_title = QLabel("Перефарбування за зображенням-зразком")
        reference_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(reference_title)
        reference_info = QLabel(
            "Завантаж зображення-зразок. Перший режим бере його відтінки, зберігаючи "
            "початкову світлоту цільового шару; другий переносить повний діапазон "
            "кольорів зразка від темних ділянок до світлих."
        )
        reference_info.setWordWrap(True)
        layout.addWidget(reference_info)
        reference_state = {"palette": None}
        reference_status = QLabel("Зображення-зразок не вибрано.")
        reference_status.setWordWrap(True)
        layout.addWidget(reference_status)
        reference_load_button = QPushButton("Завантажити зображення-зразок...")
        layout.addWidget(reference_load_button)
        reference_lightness_button = QPushButton("Reference Recolor — за світлотою")
        reference_full_button = QPushButton("Reference Recolor — перенести кольори зразка")
        layout.addWidget(reference_lightness_button)
        layout.addWidget(reference_full_button)

        def load_reference_image():
            path, _ = QFileDialog.getOpenFileName(
                dialog, "Вибрати зображення-зразок", "",
                "Зображення (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp)"
            )
            if not path:
                return
            image = QImage(path)
            if image.isNull():
                QMessageBox.warning(dialog, "Palette Recolo Plagin v1.9",
                                    "Не вдалося відкрити це зображення.")
                return
            palette = self._reference_palette(image)
            if not palette:
                QMessageBox.warning(dialog, "Palette Recolo Plagin v1.9",
                                    "У зображенні не знайдено видимих кольорів.")
                return
            reference_state["palette"] = palette
            reference_status.setText(
                "Зразок завантажено: {}\nУ палітрі {} кольорів.".format(
                    path.split("/")[-1], len(palette)
                )
            )

        reference_load_button.clicked.connect(load_reference_image)
        reference_lightness_button.clicked.connect(
            lambda: self._apply_reference_from_dialog(reference_state["palette"], 0, dialog)
        )
        reference_full_button.clicked.connect(
            lambda: self._apply_reference_from_dialog(reference_state["palette"], 1, dialog)
        )

        close_button = QPushButton("Закрити")
        layout.addWidget(close_button)
        close_button.clicked.connect(dialog.reject)
        dialog.exec_()

    def _apply_tint_from_dialog(self, chosen_color, dialog):
        """Apply selected hue/saturation while preserving each pixel's lightness."""
        document = Krita.instance().activeDocument()
        if document is None:
            self._error("Спочатку відкрий документ у Krita.")
            return
        node = document.activeNode()
        if node is None:
            self._error("Не вдалося визначити активний шар.")
            return
        if node.colorModel() != "RGBA" or node.colorDepth() != "U8":
            self._error("Активний шар має бути у форматі RGBA, 8-bit.")
            return

        bounds = node.bounds()
        width, height = bounds.width(), bounds.height()
        if width <= 0 or height <= 0:
            self._error("Активний шар порожній.")
            return

        try:
            raw = bytes(node.pixelData(bounds.x(), bounds.y(), width, height))
            if len(raw) != width * height * 4:
                self._error("Не вдалося прочитати пікселі активного шару.")
                return

            base_h, _, base_s = colorsys.rgb_to_hls(
                chosen_color.red() / 255.0,
                chosen_color.green() / 255.0,
                chosen_color.blue() / 255.0
            )
            output = bytearray(len(raw))
            for offset in range(0, len(raw), 4):
                b, g, r, alpha = raw[offset:offset + 4]
                if alpha == 0:
                    output[offset:offset + 4] = raw[offset:offset + 4]
                    continue
                _, lightness, _ = colorsys.rgb_to_hls(
                    r / 255.0, g / 255.0, b / 255.0
                )
                nr, ng, nb = colorsys.hls_to_rgb(base_h, lightness, base_s)
                rr, gg, bb = (int(max(0, min(255, round(v * 255))))
                              for v in (nr, ng, nb))
                output[offset:offset + 4] = bytes((bb, gg, rr, alpha))

            new_node = document.createNode(
                "Palette Recolo Plagin v1.9 (Tint {})".format(chosen_color.name().upper()),
                "paintlayer"
            )
            if new_node is None:
                self._error("Krita не змогла створити новий шар.")
                return
            parent = node.parentNode() or document.rootNode()
            parent.addChildNode(new_node, node)
            new_node.setPixelData(
                QByteArray(bytes(output)), bounds.x(), bounds.y(), width, height
            )
            document.refreshProjection()
            dialog.accept()
            QMessageBox.information(
                self._parent(), "Palette Recolo Plagin v1.9",
                "Готово! Результат додано на новий шар."
            )
        except Exception as exc:
            self._error("Помилка однотонного перефарбування: {}".format(exc))

    def _reference_palette(self, image):
        """Create a compact palette from the uploaded reference image."""
        image = image.convertToFormat(QImage.Format_ARGB32).scaled(160, 160)
        counts = Counter()
        for y in range(image.height()):
            for x in range(image.width()):
                color = image.pixelColor(x, y)
                if color.alpha() == 0:
                    continue
                rgb = (color.red(), color.green(), color.blue())
                key = tuple((v // 8) * 8 + 4 for v in rgb)
                counts[key] += 1
        return [color for color, _ in counts.most_common(128)]

    def _apply_reference_from_dialog(self, reference_palette, mode, dialog):
        """Transfer reference colors by tonal position, preserving target alpha and shape."""
        if not reference_palette:
            self._error("Спочатку завантаж зображення-зразок.")
            return
        document = Krita.instance().activeDocument()
        if document is None:
            self._error("Спочатку відкрий документ у Krita.")
            return
        node = document.activeNode()
        if node is None:
            self._error("Не вдалося визначити активний шар.")
            return
        if node.colorModel() != "RGBA" or node.colorDepth() != "U8":
            self._error("Активний шар має бути у форматі RGBA, 8-bit.")
            return
        bounds = node.bounds()
        width, height = bounds.width(), bounds.height()
        if width <= 0 or height <= 0:
            self._error("Активний шар порожній.")
            return
        try:
            raw = bytes(node.pixelData(bounds.x(), bounds.y(), width, height))
            if len(raw) != width * height * 4:
                self._error("Не вдалося прочитати пікселі активного шару.")
                return

            # Reference colors are ordered from darkest to brightest.
            reference_hls = [
                (color, colorsys.rgb_to_hls(*(v / 255.0 for v in color)))
                for color in reference_palette
            ]
            reference_hls.sort(key=lambda item: item[1][1])
            ref_min = reference_hls[0][1][1]
            ref_max = reference_hls[-1][1][1]

            # Find the tonal range of the target layer. This lets the full-palette
            # mode remap the target's dark-to-light structure onto the reference's
            # actual dark-to-light color range instead of comparing unrelated RGBs.
            target_lights = []
            for offset in range(0, len(raw), 4):
                b, g, r, alpha = raw[offset:offset + 4]
                if alpha:
                    target_lights.append(
                        colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)[1]
                    )
            if not target_lights:
                self._error("На активному шарі немає видимих пікселів.")
                return
            target_min = min(target_lights)
            target_max = max(target_lights)
            target_span = max(0.0001, target_max - target_min)
            ref_span = ref_max - ref_min

            output = bytearray(len(raw))
            for offset in range(0, len(raw), 4):
                b, g, r, alpha = raw[offset:offset + 4]
                if alpha == 0:
                    output[offset:offset + 4] = raw[offset:offset + 4]
                    continue

                _, lightness, _ = colorsys.rgb_to_hls(
                    r / 255.0, g / 255.0, b / 255.0
                )

                if mode == 0:
                    # Hue/saturation come from the closest reference tone;
                    # the target's original lightness remains unchanged.
                    _, (ref_h, _, ref_s) = min(
                        reference_hls,
                        key=lambda item: abs(item[1][1] - lightness)
                    )
                    nr, ng, nb = colorsys.hls_to_rgb(ref_h, lightness, ref_s)
                    rr, gg, bb = (
                        int(max(0, min(255, round(v * 255))))
                        for v in (nr, ng, nb)
                    )
                else:
                    # Full palette transfer: map target dark-to-light positions
                    # onto the complete reference tonal range, then use the real
                    # reference RGB color (not the target's original RGB).
                    position = (lightness - target_min) / target_span
                    mapped_lightness = ref_min + position * ref_span
                    color, _ = min(
                        reference_hls,
                        key=lambda item: abs(item[1][1] - mapped_lightness)
                    )
                    rr, gg, bb = color

                output[offset:offset + 4] = bytes((bb, gg, rr, alpha))

            mode_name = "Reference Lightness" if mode == 0 else "Reference Palette Transfer"
            new_node = document.createNode(
                "Palette Recolo Plagin v1.9 ({})".format(mode_name), "paintlayer"
            )
            if new_node is None:
                self._error("Krita не змогла створити новий шар.")
                return
            parent = node.parentNode() or document.rootNode()
            parent.addChildNode(new_node, node)
            new_node.setPixelData(
                QByteArray(bytes(output)), bounds.x(), bounds.y(), width, height
            )
            document.refreshProjection()
            dialog.accept()
            QMessageBox.information(
                self._parent(), "Palette Recolo Plagin v1.9",
                "Готово! Кольори зразка перенесено на новий шар. "
                "Форма та прозорість активного шару збережені."
            )
        except Exception as exc:
            self._error("Помилка Reference Recolor: {}".format(exc))

    def _read_merged_rgba(self):
        document = Krita.instance().activeDocument()
        if document is None:
            self._error("Спочатку відкрий документ у Krita.")
            return None
        if document.colorModel() != "RGBA" or document.colorDepth() != "U8":
            self._error(
                "Для аналізу всього зображення документ має бути RGBA, 8-bit."
            )
            return None
        width, height = document.width(), document.height()
        root = document.rootNode()
        if root is None or width <= 0 or height <= 0:
            self._error("Не вдалося отримати зведене зображення.")
            return None
        raw = bytes(root.projectionPixelData(0, 0, width, height))
        if len(raw) != width * height * 4:
            self._error("Не вдалося прочитати зведене зображення як RGBA 8-bit.")
            return None
        return raw

    def _extract_exact_colors(self, limit, refresh_callback, status_label):
        """Collect exact RGB triplets from the merged visible image, no color merging."""
        global PALETTE, EXTRACTED_COLORS
        raw = self._read_merged_rgba()
        if raw is None:
            return

        counts = Counter()
        for offset in range(0, len(raw), 4):
            b, g, r, a = raw[offset:offset + 4]
            if a == 0:
                continue
            # Count the actual stored RGB triplet. Alpha is intentionally excluded.
            counts[(r, g, b)] += 1

        if not counts:
            self._error("Не знайдено непрозорих пікселів.")
            return

        EXTRACTED_COLORS = counts.most_common()
        if limit is None:
            # Keep all exact colors for export; use up to 64 most frequent colors
            # as a practical working palette for recoloring.
            PALETTE = [color for color, frequency in EXTRACTED_COLORS[:64]]
            status_label.setText(
                "Знайдено {} унікальних RGB-кольорів. Усі збережено для експорту; "
                "для перефарбування в робочу палітру завантажено 64 найчастіші (або менше)."
                .format(len(EXTRACTED_COLORS))
            )
        else:
            PALETTE = [color for color, frequency in EXTRACTED_COLORS[:limit]]
            status_label.setText(
                "Знайдено {} унікальних RGB-кольорів; у палітру додано {} найчастіших "
                "точних кольорів. Схожі відтінки не об'єднувались."
                .format(len(EXTRACTED_COLORS), len(PALETTE))
            )
        refresh_callback()

    def _export_exact_colors(self):
        if not EXTRACTED_COLORS:
            self._error("Спочатку виконай одне з детальних вилучень кольорів.")
            return
        path, selected_filter = QFileDialog.getSaveFileName(
            self._parent(), "Зберегти детальну палітру", "Detailed_Palette.gpl",
            "GIMP Palette (*.gpl);;Text file (*.txt)"
        )
        if not path:
            return
        try:
            if path.lower().endswith(".txt"):
                with open(path, "w", encoding="utf-8") as file:
                    file.write("# RGB\tOccurrences\tHEX\n")
                    for (r, g, b), frequency in EXTRACTED_COLORS:
                        file.write("{}\t{}\t#{:02X}{:02X}{:02X}\n".format(
                            r, g, b, frequency, r, g, b
                        ))
            else:
                if not path.lower().endswith(".gpl"):
                    path += ".gpl"
                with open(path, "w", encoding="utf-8") as file:
                    file.write("GIMP Palette\n")
                    file.write("Name: Palette Recolo Plagin v1.9 Detailed\n")
                    file.write("Columns: 8\n")
                    file.write("# Exact RGB colors; similar shades are not merged\n")
                    for (r, g, b), frequency in EXTRACTED_COLORS:
                        file.write("{:3d} {:3d} {:3d}\tColor {:02X}{:02X}{:02X} ({})\n".format(
                            r, g, b, r, g, b, frequency
                        ))
            QMessageBox.information(
                self._parent(), "Palette Recolo Plagin v1.9",
                "Експортовано {} точних кольорів.".format(len(EXTRACTED_COLORS))
            )
        except Exception as exc:
            self._error("Не вдалося експортувати палітру: {}".format(exc))

    def _extract_palette_into_dialog(self, count, refresh_callback):
        global PALETTE
        document = Krita.instance().activeDocument()
        if document is None:
            self._error("Спочатку відкрий документ у Krita.")
            return

        if document.colorModel() != "RGBA" or document.colorDepth() != "U8":
            self._error(
                "Для аналізу всього зображення документ має бути у форматі RGBA, 8-bit.\n"
                "Зроби копію документа та конвертуй її через Image → Convert Image Color Space."
            )
            return

        width, height = document.width(), document.height()
        if width <= 0 or height <= 0:
            self._error("Документ має порожній розмір.")
            return

        try:
            root = document.rootNode()
            if root is None:
                self._error("Не вдалося отримати кореневий вузол документа.")
                return
            raw = bytes(root.projectionPixelData(0, 0, width, height))
            if len(raw) != width * height * 4:
                self._error(
                    "Не вдалося прочитати зведене зображення як RGBA 8-bit.\n"
                    "Перевір колірний формат документа."
                )
                return
            samples = self._sample_pixels(raw, count)
            if not samples:
                self._error("У зображенні не знайдено видимих пікселів.")
                return
            PALETTE = self._kmeans_palette(samples, count)
            refresh_callback()
        except Exception as exc:
            self._error("Не вдалося створити палітру: {}".format(exc))
            return

    def _apply_from_dialog(self, mode_index, dialog, limited_levels=6):
        document = Krita.instance().activeDocument()
        if document is None:
            self._error("Спочатку відкрий документ у Krita.")
            return

        node = document.activeNode()
        if node is None:
            self._error("Не вдалося визначити активний шар.")
            return

        if node.colorModel() != "RGBA" or node.colorDepth() != "U8":
            self._error(
                "Активний шар має бути у форматі RGBA, 8-bit.\n"
                "Перетвори шар у цей формат і спробуй ще раз."
            )
            return

        bounds = node.bounds()
        width, height = bounds.width(), bounds.height()
        if width <= 0 or height <= 0:
            self._error("Активний шар порожній.")
            return

        try:
            raw = bytes(node.pixelData(bounds.x(), bounds.y(), width, height))
            if len(raw) != width * height * 4:
                self._error("Не вдалося прочитати пікселі активного шару.")
                return
            output = self._recolor(raw, mode_index, limited_levels)

            if mode_index == 0:
                layer_mode = "Smooth"
            elif mode_index == 1:
                layer_mode = "Strict"
            else:
                layer_mode = "Smooth Limited {} levels".format(limited_levels)

            new_node = document.createNode(
                "Palette Recolo Plagin v1.9 ({})".format(layer_mode),
                "paintlayer"
            )
            if new_node is None:
                self._error("Krita не змогла створити новий шар.")
                return

            parent = node.parentNode() or document.rootNode()
            parent.addChildNode(new_node, node)
            new_node.setPixelData(QByteArray(output), bounds.x(), bounds.y(), width, height)
            document.refreshProjection()
            dialog.accept()
            QMessageBox.information(
                self._parent(), "Palette Recolo Plagin v1.9",
                "Готово! Результат додано на новий шар."
            )
        except Exception as exc:
            self._error("Помилка перефарбування: {}".format(exc))

    def _sample_pixels(self, raw, requested_colors):
        # Limit clustering work on very large canvases while sampling the full image.
        total = len(raw) // 4
        max_samples = 16000
        stride = max(1, total // max_samples)
        samples = []
        for pixel_index in range(0, total, stride):
            offset = pixel_index * 4
            b, g, r, a = raw[offset:offset + 4]
            if a == 0:
                continue
            # Composite partially transparent pixels over white, matching their
            # visible appearance against a neutral canvas.
            if a < 255:
                alpha = a / 255.0
                r = int(round(r * alpha + 255 * (1.0 - alpha)))
                g = int(round(g * alpha + 255 * (1.0 - alpha)))
                b = int(round(b * alpha + 255 * (1.0 - alpha)))
            samples.append((r, g, b))
        return samples

    def _kmeans_palette(self, samples, count):
        # Quantized frequency buckets give stable starting centers.
        buckets = Counter(
            ((r // 8) * 8 + 4, (g // 8) * 8 + 4, (b // 8) * 8 + 4)
            for r, g, b in samples
        )
        centers = [list(color) for color, _ in buckets.most_common(1)]
        unique = list(buckets.keys())

        # Deterministic farthest-point initialization.
        while len(centers) < min(count, len(unique)):
            candidate = max(
                unique,
                key=lambda color: (
                    min(sum((color[i] - center[i]) ** 2 for i in range(3))
                        for center in centers) * (buckets[color] ** 0.25)
                )
            )
            if list(candidate) in centers:
                break
            centers.append(list(candidate))

        if not centers:
            return [(0, 0, 0)]

        # Lloyd iterations. Samples are capped, so this remains practical in Krita.
        for _ in range(12):
            sums = [[0, 0, 0, 0] for _ in centers]
            for color in samples:
                best_index = min(
                    range(len(centers)),
                    key=lambda j: sum((color[i] - centers[j][i]) ** 2 for i in range(3))
                )
                bucket = sums[best_index]
                bucket[0] += color[0]
                bucket[1] += color[1]
                bucket[2] += color[2]
                bucket[3] += 1

            updated = []
            for index, total in enumerate(sums):
                if total[3]:
                    updated.append([int(round(total[i] / total[3])) for i in range(3)])
                else:
                    updated.append(centers[index])
            if updated == centers:
                break
            centers = updated

        palette = [tuple(max(0, min(255, v)) for v in center) for center in centers]
        # Remove duplicate colors and keep a valid non-empty palette.
        unique_palette = []
        for color in palette:
            if color not in unique_palette:
                unique_palette.append(color)
        return unique_palette

    def _recolor(self, raw, mode, limited_levels=6):
        """Recolor using Smooth (0), Strict (1), or Smooth Limited (2)."""
        result = bytearray(len(raw))
        palette_float = [tuple(channel / 255.0 for channel in color) for color in PALETTE]
        palette_hls = [colorsys.rgb_to_hls(*color) for color in palette_float]
        levels = max(2, int(limited_levels))

        for offset in range(0, len(raw), 4):
            b, g, r, alpha = raw[offset:offset + 4]
            if alpha == 0:
                result[offset:offset + 4] = raw[offset:offset + 4]
                continue

            if mode in (0, 2):
                h, lightness, saturation = colorsys.rgb_to_hls(
                    r / 255.0, g / 255.0, b / 255.0
                )
                best = min(
                    palette_hls,
                    key=lambda item: (item[0] - h) ** 2 + (item[2] - saturation) ** 2
                )
                if mode == 2:
                    # Quantize lightness while retaining Smooth's palette hue/saturation.
                    lightness = round(lightness * (levels - 1)) / float(levels - 1)
                nr, ng, nb = colorsys.hls_to_rgb(best[0], lightness, best[2])
                rgb = tuple(
                    int(max(0, min(255, round(v * 255)))) for v in (nr, ng, nb)
                )
            else:
                rgb = min(
                    PALETTE,
                    key=lambda color: (color[0] - r) ** 2
                    + (color[1] - g) ** 2 + (color[2] - b) ** 2
                )

            result[offset:offset + 4] = bytes((rgb[2], rgb[1], rgb[0], alpha))
        return bytes(result)

    def _error(self, message):
        QMessageBox.warning(self._parent(), "Palette Recolo Plagin v1.9", message)
