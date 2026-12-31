from .palette_recolor_studio import PaletteRecolorStudio

from krita import Krita
Krita.instance().addExtension(PaletteRecolorStudio(Krita.instance()))
