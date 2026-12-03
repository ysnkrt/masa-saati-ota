# Pico sohbet channel: updater compiled with the matching application.
import sys
def run(app):
    return app._ota_core(app,sys.modules[__name__],False)
def has_update(app):
    return app._ota_core(app,sys.modules[__name__],True)
