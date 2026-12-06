# ty: ignore[unresolved-attribute]
'''Demo for the Continuous Wavelet Tranform for multiresolution audio analysis.'''
import multiprocessing
import sys
import time
from copy import copy
from pathlib import Path

import fcwt
import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QMimeData, QThreadPool
from PyQt6.QtGui import QColor, QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QMessageBox, QWidget
from pyqtgraph import AxisItem, GraphicsLayoutWidget, ImageItem, PlotItem
from pyqtgraph.parametertree import Parameter, ParameterTree
from pyqtwaitingspinner import SpinnerParameters, WaitingSpinner

from .background_workers import BackgroundWorker
from .wav import read_wav

pg.setConfigOptions(antialias=True, useOpenGL=True, enableExperimental=True)
spin_param = SpinnerParameters(
    roundness=100.0,
    # fade=47.66,
    # radius=28,
    # lines=127,
    line_length=21,
    line_width=26,
    # speed=0.71,
    color = QColor(255, 255, 255),
)

class WaveletGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.sr = 48000
        self.fn = 100
        self.audio_data = np.array([])
        self.cwt_data = []

        self.com_times = []

        self.tick_number = 15
        self.tick_desnity = int(100 / self.tick_number)
        self.fcwt_obj = None

        self.morl = None
        self.scales:fcwt.Scales|None = None
        self.optimization = True
        self.normalization = True

        self.central_widget = QWidget()
        self.plot = GraphicsLayoutWidget()

        self._setup_ui()
        self.setAcceptDrops(True)
        self.resize(1600, 900)

        self.threadpool = QThreadPool()
        self.worker = BackgroundWorker(self.compute_cwt)
        self.spinner = WaitingSpinner(
            self.plot,
            spin_param
            )

    def _setup_ui(self):
        self.setWindowTitle("Wavelet Visualizer")
        self.audio_plot:PlotItem = self.plot.addPlot(row=0, col=0, title="Input Signal")
        self.audio_plot.setMouseEnabled(x=True, y=False)

        self.t_axis:AxisItem = self.audio_plot.getAxis("bottom")
        self.t_axis.setLabel("Time [s]")
        self.amp_axis:AxisItem = self.audio_plot.getAxis("left")
        self.amp_axis.setLabel("Amplitude", units="V")

        self.wavelet_plot:PlotItem = self.plot.addPlot(row=1, col=0, title="Continuous Wavelet Transform")
        self.wavelet_plot.setMouseEnabled(x=True, y=False)
        self.wavelet_plot.setXLink(self.audio_plot)

        self.freq_axis:AxisItem = self.wavelet_plot.getAxis("left")
        self.freq_axis.setLabel("Frequency", units="Hz")
        self.time_axis:AxisItem = self.wavelet_plot.getAxis("bottom")
        self.time_axis.setLabel("Time [s]")

        self.img = ImageItem()
        self.wavelet_plot.addItem(self.img)

        self.cm = pg.colormap.get("inferno")
        self.color_bar = pg.ColorBarItem(values=(-80, 0), colorMap=self.cm, limits=(-600,20))
        self.color_bar.setLabel("right", "Gain", "dB")
        self.color_bar.setImageItem(self.img, insert_in=self.wavelet_plot)

        self.win_layout = QHBoxLayout(self.central_widget)
        self.win_layout.addWidget(self.plot, 3)
        self._add_parameter()
        self.setCentralWidget(self.central_widget)

    def _add_parameter(self):
        self.ch_param = Parameter.create(name='Vizualization', type='group', children=[
            dict(name='channel', type='checklist', limits=[1],exclusive=True, delay=0.5, title='Channels')
        ])
        self.info_param = Parameter.create(name='Information', type='group', children=[
            dict(name='Sample Rate', type='int', value=None, readonly=True),
            dict(name='# of Freqs4CWT', type='int', value=None, readonly=False),
            dict(name='Number of Samples', type='int', value=None, readonly=True),
            dict(name='Total Computation Time', type='int', value=None, units='ms', readonly=True),
            dict(name='Computation Time per ch', type='int', value=None, units='ms', readonly=True)
        ])

        def channel_select(_param, _value):
            self.update_plot(**self.ch_param)

        def redo_cwt(_param, _value):
            fn:int = self.info_param.child("# of Freqs4CWT").value()
            if fn != self.fn and self.audio_data.size > 0:
                self.fn = fn
                self.setup_cwt()
                self.compute_background()

        self.ch_param.child('channel').sigValueChanged.connect(channel_select)
        self.info_param.child("# of Freqs4CWT").sigValueChanged.connect(redo_cwt)

        tree = ParameterTree(None, False)
        tree.addParameters(self.info_param, showTop=True)
        tree.addParameters(self.ch_param, showTop=False)
        self.win_layout.addWidget(tree, 1)
        tree.setColumnWidth(0, 550)

    def setup_cwt(self):
        n_threads = multiprocessing.cpu_count() - 2

        self.morl = fcwt.Morlet(2.0)
        self.scales = fcwt.Scales(self.morl, fcwt.FCWT_LOGSCALES, self.sr, 20, round(self.sr/2), self.fn)
        self.fcwt_obj = fcwt.FCWT(self.morl, n_threads, self.optimization, self.normalization)
        # if self.optimization:
        #     self.create_optimization(self.audio_data[0].size)

    def create_optimization(self, max_size:int, fftw_flag="FFTW_PATIENT"):
        self.fcwt_obj.create_FFT_optimization_plan(max_size, fftw_flag)

    def compute_cwt(self):
        if self.fcwt_obj is None:
            self.setup_cwt()
            self.fcwt_obj:fcwt.FCWT
            self.scales:fcwt.Scales

        # Allocate memory for the output and frequency array
        output = np.zeros((self.fn, self.audio_data[0].size), dtype=np.complex64)
        freqs = np.zeros(self.fn, dtype=np.float32)

        channels, _ = self.audio_data.shape
        self.cwt_data = []
        self.com_times = []
        for ch in range(channels):
            data = self.audio_data[ch]

            t0 = time.time()
            self.fcwt_obj.cwt(data, self.scales, output)
            self.scales.getFrequencies(freqs)
            t1 = time.time() - t0
            self.com_times.append(t1)
            self.cwt_data.append((copy(freqs), copy(output)))
            print(f"Channel {ch+1} CWT computation time: {t1:.4f} seconds")

        if self.worker.running:
            self.worker.dispose()
        return freqs, output

    def update_plot(self, channel:int):
        channel = channel - 1
        freqs, output = self.cwt_data[channel]
        fn, samples = output.shape

        self.tick_desnity = int(fn / self.tick_number)
        t_ticks_density = round(samples/ 20)
        freq_ticks = [(float(i), str(round(freqs[-i], 0))) for i in
                                                        range(self.tick_desnity, fn, self.tick_desnity)]
        time_ticks = [(float(i), str(round(i/self.sr, 2))) for i in range(0, samples, t_ticks_density)]

        flip_output = np.flipud((np.abs(output)))
        log_output = 10 * np.log10(flip_output, out=np.zeros_like(flip_output, dtype=np.float32), where=(flip_output != 0))

        self.freq_axis.setTicks([freq_ticks])
        self.time_axis.setTicks([time_ticks])
        self.t_axis.setTicks([time_ticks])

        self.audio_plot.plot(self.audio_data[channel], clear=True)
        self.img.setImage(log_output.T)
        self.color_bar.setLevels((-40,0))

    def update_info(self):
        channels, samples = self.audio_data.shape
        tot_com_time = sum(self.com_times) * 1000
        avg_com_time = np.mean(self.com_times) * 1000

        self.ch_param.child("channel").updateLimits(None, [i + 1 for i in range(channels)])
        self.ch_param.child("channel").setValue(1)
        self.info_param.child("Sample Rate").setValue(self.sr)
        self.info_param.child("# of Freqs4CWT").setValue(self.fn)
        self.info_param.child("Number of Samples").setValue(samples)
        self.info_param.child("Total Computation Time").setValue(tot_com_time)
        self.info_param.child("Computation Time per ch").setValue(avg_com_time)

    def save(self, file_path:str):
        self.img.save(file_path)

    def dragEnterEvent(self, event: QDragEnterEvent|None):  # noqa: N802
        if isinstance(event, QDragEnterEvent):
            mime_data = event.mimeData()
            if isinstance(mime_data, QMimeData):
                if mime_data.hasUrls():
                    event.acceptProposedAction()
                else:
                    event.ignore()

    def dropEvent(self, event: QDropEvent|None):  # noqa: N802
            if isinstance(event, QDropEvent):
                mime_data = event.mimeData()
                if isinstance(mime_data, QMimeData):
                    urls = mime_data.urls()
                    for url in urls:
                        file_path = url.toLocalFile()
                        if Path(file_path).suffix.lower() == ".wav":
                            print(f"Loading file: {file_path}")
                            self.read_file(file_path)
                        else:
                            QMessageBox.warning(self, "Invalid File", "Please drop a valid .wav file.")
                            return

    def read_file(self, file_path:str):
        audio_wave, fs= read_wav(file_path)
        print("File loaded successfully.")

        self.setWindowTitle(f"Wavelet Visualizer | {Path(file_path).name}")

        audio_wave: np.ndarray = audio_wave.astype('float32')
        audio_wave = audio_wave.T if audio_wave.ndim != 1 else np.array([audio_wave])

        self.audio_data = audio_wave
        self.sr = fs
        self.compute_background()

    def compute_background(self):
        def update_gui():
            self.update_plot(**self.ch_param)
            self.update_info()
            self.spinner.stop()

        self.worker = BackgroundWorker(self.compute_cwt)
        self.worker.signals.finished.connect(update_gui)

        self.spinner.start()
        self.threadpool.start(self.worker)
