import sys

from PyQt6.QtWidgets import QApplication

from .viz import WaveletGUI


def show():
    app = QApplication(sys.argv)
    window = WaveletGUI()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    show()
