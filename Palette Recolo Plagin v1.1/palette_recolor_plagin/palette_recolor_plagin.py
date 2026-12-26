# Palette Recolor Studio - Krita Python plugin
# Pure Python / Krita API implementation; no Pillow or NumPy dependency.

import colorsys
from collections import Counter
from krita import Extension, Krita
from PyQt5.QtWidgets import QMessageBox, QInputDialog
from PyQt5.QtCore import QByteArray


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
            "palette_recolor_studio", "Palette Recolor Studio...", "tools"
        )
        action.triggered.connect(self.run)

        extract_action = window.createAction(
            "palette_recolor_extract", "Create Palette from Whole Image...", "tools"
        )
        extract_action.triggered.connect(self.create_palette_from_image)

    def _parent(self):
        window = Krita.instance().activeWindow()
        return window.qwindow() if window else None

    def run(self):
        global PALETTE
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
                "Ця версія перефарбовує активний шар у форматі RGBA, 8-bit.\n"
                "Перетвори активний шар у RGBA 8-bit і спробуй ще раз."
            )
            return

        modes = ["Smooth — зберігати світлоту", "Strict — точні кольори палітри"]
        selected, ok = QInputDialog.getItem(
            self._parent(), "Palette Recolor Studio",
            "Режим перефарбування:", modes, 0, False
        )
        if not ok:
            return

        bounds = node.bounds()
        width, height = bounds.width(), bounds.height()
        if width <= 0 or height <= 0:
            self._error("Активний шар порожній.")
            return

        raw = bytes(node.pixelData(bounds.x(), bounds.y(), width, height))
        if len(raw) != width * height * 4:
            self._error("Не вдалося прочитати пікселі активного шару як RGBA.")
            return

        smooth = selected.startswith("Smooth")
        try:
            output = self._recolor(raw, smooth)
        except Exception as exc:
            self._error("Помилка перефарбування: {}".format(exc))
            return

        new_node = document.createNode(
            "Palette Recolor Studio ({})".format("Smooth" if smooth else "Strict"),
            "paintlayer"
        )
        if new_node is None:
            self._error("Krita не змогла створити новий шар.")
            return

        parent = node.parentNode() or document.rootNode()
        parent.addChildNode(new_node, node)
        new_node.setPixelData(QByteArray(output), bounds.x(), bounds.y(), width, height)
        document.refreshProjection()
        QMessageBox.information(
            self._parent(), "Palette Recolor Studio",
            "Готово! Результат додано на новий шар."
        )

    def create_palette_from_image(self):
        """Extract a representative palette from the complete visible document."""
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

        count, ok = QInputDialog.getInt(
            self._parent(), "Create Palette from Whole Image",
            "Кількість кольорів у палітрі:", 15, 2, 64, 1
        )
        if not ok:
            return

        width, height = document.width(), document.height()
        if width <= 0 or height <= 0:
            self._error("Документ має порожній розмір.")
            return

        try:
            # projectionPixelData reads the merged, visible result of all layers.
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
        except Exception as exc:
            self._error("Не вдалося створити палітру: {}".format(exc))
            return

        swatches = ["#{:02X}{:02X}{:02X}".format(*c) for c in PALETTE]
        QMessageBox.information(
            self._parent(), "Palette Recolor Studio",
            "Палітру створено з усього видимого зображення!\n\n"
            + "   ".join(swatches)
            + "\n\nВона вже встановлена для наступного запуску Palette Recolor Studio."
        )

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

    def _recolor(self, raw, smooth):
        result = bytearray(len(raw))
        palette_float = [tuple(channel / 255.0 for channel in color) for color in PALETTE]
        palette_hls = [colorsys.rgb_to_hls(*color) for color in palette_float]

        for offset in range(0, len(raw), 4):
            b, g, r, alpha = raw[offset:offset + 4]
            if alpha == 0:
                result[offset:offset + 4] = raw[offset:offset + 4]
                continue

            if smooth:
                h, lightness, saturation = colorsys.rgb_to_hls(
                    r / 255.0, g / 255.0, b / 255.0
                )
                best = min(
                    palette_hls,
                    key=lambda item: (item[0] - h) ** 2 + (item[2] - saturation) ** 2
                )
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
        QMessageBox.warning(self._parent(), "Palette Recolor Studio", message)
