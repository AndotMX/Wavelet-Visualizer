'''Wav file handler functions.'''
import numpy as np
import soundfile as sf


def read_wav(file_path) -> tuple[np.ndarray, int]:
    '''Read a wav file and return the data and sample rate.'''

    data, samplerate = sf.read(file_path)
    return data, samplerate
