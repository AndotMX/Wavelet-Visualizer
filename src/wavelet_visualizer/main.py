import sys

from PyQt6.QtWidgets import QApplication

from .viz import WaveletGUI

app = QApplication(sys.argv)
window = WaveletGUI()
window.show()
sys.exit(app.exec())