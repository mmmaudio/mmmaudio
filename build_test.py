import sys
import os
import multiprocessing

from mmm_python import *

import time


def main():
    cwd = os.getcwd()
    print(cwd)
    precomp = (cwd + '/dependencies/MMMAudioEngine.hash-mmm_audio-593fcc2b43218b87.so', cwd + "/dependencies/ManyOscillatorsGraph.hash-9ee300b650c05649.so")
    
    mmm_audio = MMMAudio(precompiled=precomp)
    mmm_audio.start_audio()
    
    time.sleep(10)

    return

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()